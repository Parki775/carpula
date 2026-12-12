"""Eval run (CI): the pricing criteria from the architecture, on fixed cases. No API key needed.

C1 the price follows the formula, checked against a separate calculation
C3 bad or missing inputs are refused with the field named, never guessed (K1)
C4 a price the driver saved is never changed (K3)
"""

from decimal import Decimal

import pytest

from app import db as database
from app.models import Trip
from app.pricing import orchestrator, rules
from conftest import car_id, signup, tomorrow

# (km, minutes, seats, fuel, L/100km, MAD/L, tolls, expected per seat)
C1_CASES = [
    (200, 150, 3, "diesel", "4.1", "15.89", "36", "80.43"),   # Ifrane -> Rabat, Logan dCi (the pitch)
    (200, 150, 3, "petrol", "5.5", "14.29", "36", "89.40"),   # same trip, Logan TCe
    (200, 150, 3, "petrol", "6.9", "14.29", "36", "102.73"),  # same trip, Tucson
    (70, 65, 1, "diesel", "4.1", "15.89", "0", "78.10"),      # Ifrane -> Fez, one seat
    (390, 300, 4, "diesel", "4.1", "15.89", "90", "123.52"),  # Oujda -> Ifrane, full car
    (670, 480, 2, "petrol", "6.9", "14.29", "80", "490.31"),  # Agadir, long and thirsty
]


@pytest.mark.parametrize("km, minutes, seats, fuel, l100, price, tolls, expected", C1_CASES)
def test_C1_price_correct(km, minutes, seats, fuel, l100, price, tolls, expected):
    inputs = rules.PriceInputs(km, minutes, seats, fuel, Decimal(l100), Decimal(price), Decimal(tolls))
    per_seat = rules.compute(inputs)["per_seat_mad"]
    assert per_seat == Decimal(expected)
    assert abs(orchestrator._independent_price(inputs) - float(per_seat)) <= 0.01


@pytest.mark.parametrize("args, field", [
    ((0, 60, 2), "km"), ((70, 0, 2), "minutes"), ((70, 60, 0), "seats"), ((70, 60, 5), "seats"),
    ((2000, 60, 2), "km"),
])
def test_C3_bad_trip_input_is_named(args, field):
    assert rules.invalid_field(*args) == field


@pytest.mark.parametrize("fuel, l100, field", [
    (None, None, "car_model"), ("diesel", None, "l_per_100km"), (None, Decimal("5"), "fuel_type"),
    ("lpg", Decimal("5"), "fuel_type"), ("diesel", Decimal("1"), "l_per_100km"), ("petrol", Decimal("40"), "l_per_100km"),
])
def test_C3_bad_car_input_is_named(fuel, l100, field):
    assert rules.missing_car_field(fuel, l100) == field


def test_C3_end_to_end_no_guess(client, agent):
    driver = signup(client, "Eval Driver")
    trip = client.post("/trips", headers=driver, json={"origin": "Ifrane", "destination": "Rabat", "seats": 3,
                                                       "departure_at": tomorrow()}).json()
    trip = client.get(f"/trips/{trip['id']}", headers=driver).json()
    assert trip["status"] == "no_price" and trip["no_price_field"] == "car_model" and trip["fair_price"] is None
    with database.SessionLocal() as db:
        assert orchestrator.latest_log(db, trip["id"]).criteria["C3_refuses_bad_input"] is True


@pytest.mark.parametrize("own", [None, "80.43", "90", "61.5", "150"])
def test_C4_driver_price_kept(client, agent, own):
    driver = signup(client, "Eval Keeper")
    trip_id = client.post("/trips", headers=driver, json={
        "origin": "Ifrane", "destination": "Rabat", "seats": 3, "departure_at": tomorrow(), "car_model_id": car_id(),
    }).json()["id"]
    body = {"price": own} if own else None
    saved = client.post(f"/trips/{trip_id}/save-price", headers=driver, json=body).json()["price"]
    # Everything that could touch the price afterwards:
    client.post(f"/trips/{trip_id}/save-price", headers=driver, json={"price": "1"})
    client.post(f"/trips/{trip_id}/reprice", headers=driver)
    orchestrator.price_trip(trip_id)
    orchestrator.review_price(trip_id)
    with database.SessionLocal() as db:
        assert str(db.get(Trip, trip_id).price) == saved
        verdict = orchestrator.latest_log(db, trip_id, "verdict")
        assert verdict.criteria["C4_driver_price_kept"] is True
