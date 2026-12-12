"""A driver whose car isn't listed types its make and model: the car agent looks it up, an admin
approves, and the ride gets its price. Until then: no price, never a guess."""

import json

from sqlalchemy import select

from app import db as database
from app.agents import car_lookup
from app.agents.fuel_watch import FuelReply
from app.models import Notification
from conftest import make_admin, signup, tomorrow

URL = "https://www.auto-data.net/en/kia-picanto-1.0"


def post(client, h, **car):
    body = {"origin": "Oujda", "destination": "Ifrane", "departure_at": tomorrow(), "seats": 2, "detour_km": 5}
    body.update(car)
    r = client.post("/trips", json=body, headers=h)
    assert r.status_code == 201, r.text
    return client.get(f"/trips/{r.json()['id']}", headers=h).json()


def good_agent(system, user, timeout):
    return FuelReply(text=json.dumps({"status": "ok", "fuel_type": "petrol", "engine": "1.0 MPI",
                                      "l_per_100km": 4.9, "sources": [{"url": URL, "quote": "Fuel consumption 4.9 l/100 km"}]}),
                     seen_urls={URL})


def titles(user_email):
    from app.models import User
    with database.SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == user_email))
        return [n.title for n in db.scalars(select(Notification).where(Notification.user_id == uid))]


def test_typed_car_waits_then_gets_priced_after_approval(client, monkeypatch):
    monkeypatch.setattr(car_lookup, "agent_factory", lambda: good_agent)
    admin = signup(client, "Car Boss")
    make_admin("car.boss@aui.ma")
    driver = signup(client, "Kia Driver")

    t = post(client, driver, car_make="Kia", car_model="Picanto 1.0")
    assert t["status"] == "no_price" and t["no_price_field"] == "car_lookup" and t["price"] is None
    assert "Car to approve" in titles("car.boss@aui.ma")

    proposal = client.get("/admin/car-lookups", headers=admin).json()[0]
    assert proposal["status"] == "pending" and proposal["l_per_100km"] == "4.9"
    assert client.post(f"/admin/car-lookups/{proposal['id']}/approve", headers=admin).status_code == 200

    t = client.get(f"/trips/{t['id']}", headers=driver).json()
    assert t["status"] == "priced" and t["suggested_price"] is not None
    assert t["car"]["label"] == "Kia Picanto 1.0" and str(t["car"]["l_per_100km"]) == "4.9"


def test_not_found_tells_driver_and_admin_then_manual_add_prices_it(client):
    admin = signup(client, "Hand Admin")
    make_admin("hand.admin@aui.ma")
    driver = signup(client, "Rare Driver")
    t = post(client, driver, car_make="Lada", car_model="Niva 1.7")  # AI off in tests: nothing found
    assert t["no_price_field"] == "car_lookup"
    assert "Your car needs a check" in titles("rare.driver@aui.ma")
    assert "Car to add by hand" in titles("hand.admin@aui.ma")

    r = client.post("/admin/car-models", headers=admin,
                    json={"make": "Lada", "model": "Niva 1.7", "fuel_type": "petrol", "l_per_100km": 9.5})
    assert r.status_code == 201
    t = client.get(f"/trips/{t['id']}", headers=driver).json()
    assert t["status"] == "priced" and str(t["car"]["l_per_100km"]) == "9.5"


def test_typed_name_of_a_listed_car_uses_the_list(client):
    driver = signup(client, "Logan Driver")
    t = post(client, driver, car_make="dacia", car_model="logan 1.5 dci 95")
    assert t["status"] == "priced" and t["car"]["label"] == "Dacia Logan 1.5 dCi 95"


def test_one_lookup_for_many_drivers(client, monkeypatch):
    calls = []

    def counting(system, user, timeout):
        calls.append(1)
        return good_agent(system, user, timeout)
    monkeypatch.setattr(car_lookup, "agent_factory", lambda: counting)
    post(client, signup(client, "First Kia"), car_make="Kia", car_model="Picanto 1.0")
    post(client, signup(client, "Second Kia"), car_make="Kia", car_model="Picanto 1.0")
    assert len(calls) == 1
