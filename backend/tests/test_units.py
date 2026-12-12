"""Unit tests: each one calls a single function and checks what it returns."""

from decimal import Decimal

import pytest

from app import geo
from app.pricing import harness, rules


def test_money_rounds_half_up_to_cents():
    assert rules.money(Decimal("80.425")) == Decimal("80.43")


def test_compute_ifrane_rabat_per_seat():
    inputs = rules.PriceInputs(200, 150, 3, "diesel", Decimal("4.1"), Decimal("15.89"), Decimal("36"))
    assert rules.compute(inputs)["per_seat_mad"] == Decimal("80.43")


@pytest.mark.parametrize("pct, label", [
    ("-0.1", "below_cost"), ("0", "fair"), ("10", "fair"), ("10.1", "above_cost"),
    ("30", "above_cost"), ("30.1", "well_above_cost"),
])
def test_label_for_threshold_edges(pct, label):
    assert rules.label_for(Decimal(pct)) == label


def test_price_gap_difference_and_percent():
    gap = rules.price_gap(Decimal("132.31"), Decimal("150"))
    assert gap["diff_mad"] == Decimal("17.69")
    assert gap["diff_pct"] == Decimal("13.4")
    assert gap["allowed_label"] == "above_cost"


def test_full_path_lists_every_town_in_driving_order():
    assert geo.full_path("Casablanca", "Ifrane") == ["Casablanca", "Rabat", "Khemisset", "Meknes", "Ifrane"]


def test_full_path_reverse_direction():
    assert geo.full_path("Ifrane", "Rabat") == ["Ifrane", "Meknes", "Khemisset", "Rabat"]


def test_full_path_refuses_two_corridors():
    with pytest.raises(geo.NoRoute):
        geo.full_path("Casablanca", "Fez")


def test_offsets_are_km_and_minutes_from_the_first_stop():
    assert geo.offsets(["Rabat", "Meknes", "Ifrane"]) == [(0, 0), (138, 90), (200, 150)]


def test_c5_ok_accepts_only_input_numbers():
    allowed = harness.number_set([Decimal("80.43"), 3])
    assert harness.c5_ok(["Per seat: 80.43 MAD for 3 seats."], allowed) is True
    assert harness.c5_ok(["Per seat: 79 MAD."], allowed) is False


def test_c5_ok_blocks_contact_details():
    allowed = harness.number_set([Decimal("80.43")])
    assert harness.c5_ok(["80.43 MAD, message me on WhatsApp."], allowed) is False
