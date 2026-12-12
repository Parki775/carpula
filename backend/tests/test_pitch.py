"""The pitch features: car model + fuel type in the formula, the driver's own price, the agent's
verdict, and city-to-city trips."""

import json
from decimal import Decimal

from app import db as database
from app.models import FuelPrice, PriceLog, Trip
from app.pricing import harness, orchestrator, rules
from app.pricing.agent import AgentTimeout
from conftest import FakeAgent, car_id, make_admin, signup, tomorrow


def post(client, headers, **overrides):
    body = {"origin": "Ifrane", "destination": "Rabat", "departure_at": tomorrow(), "seats": 3,
            "car_model_id": car_id()}
    body.update(overrides)
    return client.post("/trips", json=body, headers=headers)


def get(client, headers, trip_id, **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    return client.get(f"/trips/{trip_id}" + (f"?{qs}" if qs else ""), headers=headers).json()


# ── 1. Car model and fuel type ───────────────────────────────────────────

def test_acceptance_ifrane_to_rabat_logan_dci(client):
    youssef = signup(client, "Youssef A")
    trip = get(client, youssef, post(client, youssef).json()["id"])
    assert [s["place"] for s in trip["stops"]] == ["Ifrane", "Meknes", "Khemisset", "Rabat"]
    assert trip["km"] == 200 and trip["minutes"] == 150
    assert trip["car"] == {"label": "Dacia Logan 1.5 dCi 95", "fuel_type": "diesel", "l_per_100km": "4.1"}
    # 200 × 4.1 ÷ 100 × 15.89 = 130.30; tolls 18 + 18; 150 min × 0.5; ÷ 3 seats
    assert trip["breakdown"] == {"fuel_mad": "130.30", "tolls_mad": "36.00", "time_mad": "75.00",
                                 "trip_mad": "241.30", "per_seat_mad": "80.43"}
    assert trip["fair_price"] == "80.43" and trip["status"] == "priced"
    with database.SessionLocal() as db:
        entry = orchestrator.latest_log(db, trip["id"])
        assert entry.criteria["C1_price_correct"] is True
        assert entry.inputs["fuel_mad_per_l"] == "15.89" and entry.inputs["litres"] == "8.20"


def test_petrol_car_uses_the_petrol_price(client):
    driver = signup(client, "Driver P")
    trip = get(client, driver, post(client, driver, destination="Fez", car_model_id=car_id("Hyundai Tucson 1.6 T-GDI 177")).json()["id"])
    # 70 × 6.9 ÷ 100 × 14.29 = 69.02; no tolls; 65 × 0.5 = 32.50; ÷ 3
    assert trip["breakdown"]["fuel_mad"] == "69.02" and trip["fair_price"] == "33.84"


def test_own_car_typed_in(client):
    driver = signup(client, "Driver O")
    trip = get(client, driver, post(client, driver, car_model_id=None, fuel_type="diesel", l_per_100km=4.1).json()["id"])
    assert trip["car"]["label"] == "Own car" and trip["fair_price"] == "80.43"


def test_missing_car_data_means_no_price_naming_the_field(client, agent):
    driver = signup(client, "Driver M")
    for extra, field in [({}, "car_model"), ({"fuel_type": "petrol"}, "l_per_100km"),
                         ({"l_per_100km": 5.5}, "fuel_type")]:
        trip = get(client, driver, post(client, driver, car_model_id=None, **extra).json()["id"])
        assert trip["status"] == "no_price" and trip["no_price_field"] == field and trip["fair_price"] is None
    assert agent.calls == 0  # K1: nothing is guessed, so nothing is explained


def test_missing_petrol_price_means_no_price(client):
    with database.SessionLocal() as db:
        db.query(FuelPrice).filter_by(fuel="petrol").delete()
        db.commit()
    driver = signup(client, "Driver Q")
    trip = get(client, driver, post(client, driver, car_model_id=car_id("Dacia Logan 1.0 TCe 100")).json()["id"])
    assert trip["status"] == "no_price" and trip["no_price_field"] == "gas_price:petrol"
    # A diesel car on the same road still gets its price.
    assert get(client, driver, post(client, driver).json()["id"])["fair_price"] == "80.43"


def test_unknown_car_model_is_refused(client):
    driver = signup(client, "Driver U")
    assert post(client, driver, car_model_id=999).status_code == 422


def test_cars_list_and_admin_edits(client):
    user = signup(client, "Admin A")
    assert {c["label"] for c in client.get("/cars", headers=user).json()} == {
        "Dacia Logan 1.5 dCi 95", "Dacia Logan 1.0 TCe 100", "Hyundai Tucson 1.6 T-GDI 177"}
    new = {"make": "Renault", "model": "Clio 1.5 dCi 85", "fuel_type": "diesel", "l_per_100km": 3.9}
    assert client.post("/admin/car-models", json=new, headers=user).status_code == 403
    make_admin("admin.a@aui.ma")
    car = client.post("/admin/car-models", json=new, headers=user).json()
    assert car["label"] == "Renault Clio 1.5 dCi 85" and car["l_per_100km"] == "3.9"
    assert client.post("/admin/car-models", json=new, headers=user).status_code == 409
    edited = client.put(f"/admin/car-models/{car['id']}", json={**new, "l_per_100km": 4.2, "active": False},
                        headers=user).json()
    assert edited["l_per_100km"] == "4.2" and edited["active"] is False
    assert "Renault Clio 1.5 dCi 85" not in {c["label"] for c in client.get("/cars", headers=user).json()}


def test_editing_a_car_never_changes_a_posted_trip(client):
    driver = signup(client, "Driver E")
    trip_id = post(client, driver).json()["id"]
    make_admin("driver.e@aui.ma")
    client.put(f"/admin/car-models/{car_id()}", headers=driver,
               json={"make": "Dacia", "model": "Logan 1.5 dCi 95", "fuel_type": "diesel", "l_per_100km": 9})
    assert get(client, driver, trip_id)["car"]["l_per_100km"] == "4.1"


# ── 2. The driver's own price, and 3. the agent's verdict ────────────────

def test_driver_sets_own_price_and_riders_see_both(client, agent):
    youssef, salma = signup(client, "Youssef A"), signup(client, "Salma B")
    trip_id = post(client, youssef).json()["id"]

    saved = client.post(f"/trips/{trip_id}/save-price", json={"price": 90}, headers=youssef).json()
    assert saved["price"] == "90.00" and saved["fair_price"] == "80.43" and saved["status"] == "open"
    assert saved["price_gap"] == {"diff_mad": "9.57", "diff_pct": "11.9"}
    assert agent.tasks == ["explain", "verdict"]

    found = client.get("/trips?from=Ifrane&to=Rabat", headers=salma).json()
    assert len(found) == 1
    t = found[0]
    assert t["fair_price"] == "80.43" and t["price"] == "90.00"
    assert t["verdict"]["label"] == "above_cost"
    assert "9.57" in t["verdict"]["note"] and "80.43" in t["verdict"]["note"]
    seg = t["segment"]
    assert seg["price_per_seat"] == "90.00" and seg["fair_price_per_seat"] == "80.43"
    assert seg["diff_per_seat"] == "9.57" and seg["fee_per_seat"] == 4.0

    # Part of the road: both prices are scaled by distance (62 of 200 km).
    part = get(client, salma, trip_id, **{"from": "Ifrane", "to": "Meknes"})["segment"]
    assert part["price_per_seat"] == "27.90" and part["fair_price_per_seat"] == "24.93"

    booking = client.post(f"/trips/{trip_id}/bookings", headers=salma,
                          json={"board": "Ifrane", "alight": "Rabat", "phone": "0612345678"}).json()
    assert booking["price_per_seat"] == "90.00" and booking["fair_price_per_seat"] == "80.43"
    assert booking["to_pay"] == "94.00"  # 90 + the 4 MAD Carpula fee

    with database.SessionLocal() as db:
        v = orchestrator.latest_log(db, trip_id, "verdict")
        assert v.verdict_label == "above_cost" and v.agent_status == "ok"
        assert v.criteria == {"C4_driver_price_kept": True, "schema_valid": True, "C5_output_filter": True,
                              "verdict_label_consistent": True}
        assert v.inputs["diff_pct"] == "11.9"


def test_no_body_keeps_the_fair_price(client, agent):
    driver = signup(client, "Driver F")
    trip_id = post(client, driver).json()["id"]
    saved = client.post(f"/trips/{trip_id}/save-price", headers=driver).json()
    assert saved["price"] == "80.43" and saved["price_gap"] == {"diff_mad": "0.00", "diff_pct": "0.0"}
    assert saved["verdict"]["label"] == "fair"


def test_driver_can_ask_less(client, agent):
    driver = signup(client, "Driver L")
    trip_id = post(client, driver).json()["id"]
    saved = client.post(f"/trips/{trip_id}/save-price", json={"price": 70}, headers=driver).json()
    assert saved["price_gap"]["diff_mad"] == "-10.43" and saved["verdict"]["label"] == "below_cost"


def test_bad_driver_prices_are_refused(client):
    driver = signup(client, "Driver B")
    trip_id = post(client, driver).json()["id"]
    for bad in (0, -5, 5000, 90.555):
        assert client.post(f"/trips/{trip_id}/save-price", json={"price": bad}, headers=driver).status_code == 422
    assert get(client, driver, trip_id)["price"] is None


def test_k3_saved_price_is_never_overwritten(client, agent):
    driver = signup(client, "Driver K")
    trip_id = post(client, driver).json()["id"]
    client.post(f"/trips/{trip_id}/save-price", json={"price": 95}, headers=driver)
    assert client.post(f"/trips/{trip_id}/save-price", json={"price": 50}, headers=driver).status_code == 409
    assert client.post(f"/trips/{trip_id}/reprice", headers=driver).status_code == 409
    # Running the orchestrator again (e.g. a duplicated event) changes nothing.
    assert orchestrator.price_trip(trip_id) is None
    orchestrator.review_price(trip_id)
    with database.SessionLocal() as db:
        assert db.get(Trip, trip_id).price == Decimal("95.00")


def test_wrong_label_hides_the_note(client, agent):
    driver = signup(client, "Driver W")
    trip_id = post(client, driver).json()["id"]
    # 90 is 11.9% above the fair price: "fair" is the wrong label.
    agent.replies = [json.dumps({"status": "ok", "missing": "", "label": "fair", "note": "This price is fair."})]
    saved = client.post(f"/trips/{trip_id}/save-price", json={"price": 90}, headers=driver).json()
    assert saved["verdict"] is None and saved["price_gap"]["diff_mad"] == "9.57"  # numbers still shown
    with database.SessionLocal() as db:
        v = orchestrator.latest_log(db, trip_id, "verdict")
        assert v.agent_status == "label_fail" and v.criteria["verdict_label_consistent"] is False


def test_invented_number_in_the_note_is_blocked(client, agent):
    driver = signup(client, "Driver I")
    trip_id = post(client, driver).json()["id"]
    agent.replies = [json.dumps({"status": "ok", "missing": "", "label": "above_cost",
                                 "note": "Most drivers on this road ask 120 MAD."})]
    saved = client.post(f"/trips/{trip_id}/save-price", json={"price": 90}, headers=driver).json()
    assert saved["verdict"] is None
    with database.SessionLocal() as db:
        assert orchestrator.latest_log(db, trip_id, "verdict").agent_status == "c5_fail"


def test_agent_down_still_shows_both_prices(client, agent):
    driver, rider = signup(client, "Driver D"), signup(client, "Rider R")
    trip_id = post(client, driver).json()["id"]
    agent.replies = [AgentTimeout(), AgentTimeout(), AgentTimeout()]
    client.post(f"/trips/{trip_id}/save-price", json={"price": 90}, headers=driver)
    t = get(client, rider, trip_id)
    assert t["verdict"] is None and t["price"] == "90.00" and t["fair_price"] == "80.43"


def test_verdict_harness_unit():
    gap = rules.price_gap(Decimal("80.43"), Decimal("90"))
    r = harness.verdict(FakeAgent(), gap, timeout=5, max_retries=2)
    assert r.status == "ok" and r.label == "above_cost" and len(r.lines) == 1
    assert harness.verdict(None, gap, 5, 2).status == "disabled"
    bad = FakeAgent()
    bad.replies = [json.dumps({"status": "ok", "missing": "", "label": "above_cost",
                               "note": "Pay the driver 90.00 MAD in cash."})]
    assert harness.verdict(bad, gap, 5, 2).status == "c5_fail"


def test_label_bands():
    assert [rules.label_for(Decimal(p)) for p in ("-0.1", "0", "10", "10.1", "30", "30.1")] == [
        "below_cost", "fair", "fair", "above_cost", "above_cost", "well_above_cost"]


# ── 4. City to city ──────────────────────────────────────────────────────

def test_city_to_city_on_one_road(client):
    driver, rider = signup(client, "Driver C"), signup(client, "Rider C")
    r = post(client, driver, origin="Casablanca", destination="Meknes")
    assert r.status_code == 201, r.text
    trip = get(client, driver, r.json()["id"])
    assert [s["place"] for s in trip["stops"]] == ["Casablanca", "Rabat", "Khemisset", "Meknes"]
    assert trip["km"] == 228 and trip["breakdown"]["tolls_mad"] == "59.00"  # 23 + 18 + 18
    client.post(f"/trips/{trip['id']}/save-price", headers=driver)
    assert len(client.get("/trips?from=Rabat&to=Khemisset", headers=rider).json()) == 1
    assert client.get("/trips?from=Khemisset&to=Rabat", headers=rider).json() == []  # wrong direction

    back = get(client, driver, post(client, driver, origin="Meknes", destination="Casablanca").json()["id"])
    assert [s["place"] for s in back["stops"]] == ["Meknes", "Khemisset", "Rabat", "Casablanca"]
    assert back["km"] == 228


def test_places_on_different_roads_are_refused(client):
    driver = signup(client, "Driver X")
    r = post(client, driver, origin="Casablanca", destination="Fez")
    assert r.status_code == 422 and "one road" in r.json()["detail"]
    with database.SessionLocal() as db:
        assert db.query(PriceLog).count() == 0
