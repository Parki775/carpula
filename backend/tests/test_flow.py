from datetime import datetime, timedelta

from app import db as database
from app.models import FuelPrice, TollSegment
from conftest import car_id, signup, tomorrow


def post(client, headers, **overrides):
    body = {"origin": "Oujda", "destination": "Ifrane", "departure_at": tomorrow(), "seats": 1, "detour_km": 5,
            "car_model_id": car_id()}
    body.update(overrides)
    return client.post("/trips", json=body, headers=headers)


def test_aui_email_required(client):
    r = client.post("/auth/register", json={"email": "x@gmail.com", "name": "X", "password": "password123"})
    assert r.status_code == 422


def test_full_flow_with_stops(client, agent):
    mehdi, salma, imane, anas = (signup(client, n) for n in ("Mehdi B", "Salma B", "Imane R", "Anas E"))

    # 1. Driver posts. The orchestrator prices it from the event, with the explanation.
    r = post(client, mehdi)
    assert r.status_code == 201, r.text
    trip = client.get(f"/trips/{r.json()['id']}", headers=mehdi).json()
    assert [s["place"] for s in trip["stops"]] == ["Oujda", "Taourirt", "Guercif", "Taza", "Fez", "Ifrane"]
    assert trip["status"] == "priced" and trip["price"] is None
    # (390 × 4.1 ÷ 100 × 15.89 + 90 tolls + 300 × 0.5) ÷ 1 seat
    assert trip["suggested_price"] == "494.08"
    assert len(trip["explanation"]) == 5
    assert client.get("/trips?from=Fez&to=Ifrane", headers=salma).json() == []  # not open until saved

    # 2. Only the driver's tap saves the price, once (K3).
    assert client.post(f"/trips/{trip['id']}/save-price", headers=salma).status_code == 403
    assert client.post(f"/trips/{trip['id']}/save-price", headers=mehdi).json()["price"] == "494.08"
    assert client.post(f"/trips/{trip['id']}/save-price", headers=mehdi).status_code == 409
    assert client.post(f"/trips/{trip['id']}/reprice", headers=mehdi).status_code == 409

    # 3. Salma requests Fez -> Ifrane; she pays her share of the distance (70 of 390 km).
    found = client.get("/trips?from=Fez&to=Ifrane", headers=salma).json()
    assert len(found) == 1 and found[0]["segment"]["price_per_seat"] == "88.68"
    b1 = client.post(f"/trips/{trip['id']}/bookings", headers=salma,
                     json={"board": "Fez", "alight": "Ifrane", "phone": "0612345678"}).json()
    assert b1["status"] == "requested"
    assert client.post(f"/bookings/{b1['id']}/accept", headers=salma).status_code == 403
    assert client.post(f"/bookings/{b1['id']}/accept", headers=mehdi).json()["status"] == "accepted"

    # 4. The Fez -> Ifrane part is full, but Oujda -> Taza still has the seat.
    assert client.get("/trips?from=Oujda&to=Ifrane", headers=anas).json() == []
    assert len(client.get("/trips?from=Oujda&to=Taza", headers=imane).json()) == 1
    b2 = client.post(f"/trips/{trip['id']}/bookings", headers=imane,
                     json={"board": "Oujda", "alight": "Taza", "phone": "0698765432"}).json()
    assert client.post(f"/bookings/{b2['id']}/accept", headers=mehdi).json()["to_pay"] == "270.04"

    # A request for a part that is already taken is refused.
    r = client.post(f"/trips/{trip['id']}/bookings", headers=anas,
                    json={"board": "Taza", "alight": "Ifrane", "phone": "0611111111"})
    assert r.status_code == 409

    # 5. Notifications went out through the event queue.
    kinds = lambda h: {n["kind"] for n in client.get("/notifications", headers=h).json()}  # noqa: E731
    assert kinds(mehdi) == {"price.ready", "seat.requested"}
    assert kinds(salma) == {"rider.accepted"}

    # Phone numbers are shared only between the driver and that rider.
    assert "phone" in client.get(f"/trips/{trip['id']}/bookings", headers=mehdi).json()[0]


def test_no_gas_price_means_no_price(client, agent):
    with database.SessionLocal() as db:
        db.query(FuelPrice).delete()
        db.commit()
    mehdi = signup(client, "Mehdi B")
    trip = client.get(f"/trips/{post(client, mehdi).json()['id']}", headers=mehdi).json()
    assert trip["status"] == "no_price" and trip["no_price_field"] == "gas_price:diesel" and agent.calls == 0


def test_missing_toll_on_a_highway_means_no_price(client, agent):
    with database.SessionLocal() as db:
        db.query(TollSegment).filter_by(from_place="Taza", to_place="Fez").update({"toll_mad": None})
        db.commit()
    mehdi = signup(client, "Mehdi B")
    trip = client.get(f"/trips/{post(client, mehdi).json()['id']}", headers=mehdi).json()
    assert trip["status"] == "no_price" and trip["no_price_field"] == "toll:Taza-Fez"


def test_price_still_shows_when_the_agent_is_down(client, agent):
    from app.pricing.agent import AgentTimeout

    agent.replies = [AgentTimeout(), AgentTimeout(), AgentTimeout()]
    mehdi = signup(client, "Mehdi B")
    trip = client.get(f"/trips/{post(client, mehdi, origin='Fez', seats=3).json()['id']}", headers=mehdi).json()
    assert trip["status"] == "priced" and trip["suggested_price"] is not None and trip["explanation"] is None


def test_departure_must_be_over_an_hour_away(client):
    mehdi = signup(client, "Mehdi B")
    soon = (datetime.now() + timedelta(minutes=30)).isoformat()
    assert post(client, mehdi, departure_at=soon).status_code == 422


def test_skipped_stops(client):
    mehdi = signup(client, "Mehdi B")
    trip = post(client, mehdi, skip_stops=["Taourirt", "Guercif"]).json()
    assert [s["place"] for s in trip["stops"]] == ["Oujda", "Taza", "Fez", "Ifrane"]
    assert trip["km"] == 390


def test_criteria_dashboard(client):
    from conftest import make_admin

    mehdi = signup(client, "Mehdi B")
    post(client, mehdi)
    make_admin("mehdi.b@aui.ma")
    summary = client.get("/admin/criteria", headers=mehdi).json()
    assert summary["criteria"]["C1_price_correct"]["pass_rate"] == 1.0
    assert summary["agent_status"] == {"ok": 1}


def test_route_preview(client):
    r = client.get("/trips/route?from=Ifrane&to=Fez").json()
    assert [s["place"] for s in r["stops"]] == ["Ifrane", "Fez"] and r["km"] == 70
    # City to city on one road, either direction.
    r = client.get("/trips/route?from=Fez&to=Taza").json()
    assert [s["place"] for s in r["stops"]] == ["Fez", "Taza"] and r["km"] == 110 and r["minutes"] == 75
    # Different roads aren't connected yet.
    assert client.get("/trips/route?from=Casablanca&to=Fez").status_code == 422


def test_breakdown_is_shared(client):
    mehdi = signup(client, "Mehdi B")
    trip = client.get(f"/trips/{post(client, mehdi).json()['id']}", headers=mehdi).json()
    assert trip["breakdown"] == {"fuel_mad": "254.08", "tolls_mad": "90.00", "time_mad": "150.00",
                                 "trip_mad": "494.08", "per_seat_mad": "494.08"}
