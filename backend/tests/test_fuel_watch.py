"""The fuel price agent, with a fake agent: it can only propose; an admin approves (K1)."""

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import db as database
from app import monitoring
from app.agents import fuel_watch
from app.agents.fuel_watch import FuelReply, run_fuel_check
from app.models import FuelCheck, FuelPrice, Notification
from app.pricing.agent import AgentTimeout
from conftest import car_id, make_admin, signup, tomorrow

TODAY = date(2026, 12, 7)
URL_A = "https://www.example-news.ma/carburants-prix-decembre"
URL_B = "https://prix-carburant.example.com/maroc/casablanca"
URL_C = "https://autre-site.example.org/gasoil"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(fuel_watch, "_today", lambda: TODAY)


class FakeFuelAgent:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def __call__(self, system, user, timeout):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def entry(fuel="diesel", price=16.20, day=TODAY - timedelta(days=6), sources=None):
    return {"fuel": fuel, "price_mad_per_l": price, "effective_date": day.isoformat(),
            "sources": sources if sources is not None else [
                {"url": URL_A, "quote": f"Le gasoil passe à {price:.2f} DH le litre".replace(".", ",")},
                {"url": URL_B, "quote": f"Gasoil : {price:.2f} MAD/L à Casablanca"},
            ]}


def reply(*prices, status="ok", seen=(URL_A, URL_B, URL_C), wrap=False):
    text = json.dumps({"status": status, "prices": list(prices)})
    return FuelReply(text=f"Here are the prices:\n```json\n{text}\n```" if wrap else text, seen_urls=set(seen))


def pending(db):
    return db.scalars(select(FuelPrice).where(FuelPrice.status == "pending")).all()


def test_valid_proposal_waits_for_an_admin(client):
    admin = signup(client, "Fuel Admin")
    make_admin("fuel.admin@aui.ma")
    before = monitoring.fuel_checks.labels("proposed")._value.get()

    check = run_fuel_check(FakeFuelAgent(reply(entry(), entry("petrol", 14.50), wrap=True)))
    assert check.result == "proposed" and check.reason == ""
    assert monitoring.fuel_checks.labels("proposed")._value.get() == before + 1

    with database.SessionLocal() as db:
        rows = pending(db)
        assert sorted((r.fuel, str(r.price_per_l)) for r in rows) == [("diesel", "16.20"), ("petrol", "14.50")]
        assert all(r.proposed_by == "agent" and len(r.sources) == 2 for r in rows)
        assert db.scalar(select(Notification).where(Notification.kind == "fuel.check")).title == "Fuel price to approve"

    # Pricing still uses the approved 15.89 until an admin approves.
    driver = signup(client, "Fuel Driver")
    trip = client.post("/trips", headers=driver, json={"origin": "Ifrane", "destination": "Rabat", "seats": 3,
                                                       "departure_at": tomorrow(), "car_model_id": car_id()}).json()
    assert client.get(f"/trips/{trip['id']}", headers=driver).json()["fair_price"] == "80.43"

    listed = client.get("/admin/fuel-prices/pending", headers=admin).json()
    diesel = next(p for p in listed if p["fuel"] == "diesel")
    assert diesel["sources"][0]["url"] == URL_A
    assert client.post(f"/admin/fuel-prices/{diesel['id']}/approve", headers=driver).status_code == 403
    assert client.post(f"/admin/fuel-prices/{diesel['id']}/approve", headers=admin).json()["status"] == "approved"
    assert client.post(f"/admin/fuel-prices/{diesel['id']}/approve", headers=admin).status_code == 409
    assert client.get("/admin/fuel-price", headers=admin).json()["diesel"]["price_per_l"] == "16.20"

    petrol = next(p for p in listed if p["fuel"] == "petrol")
    client.post(f"/admin/fuel-prices/{petrol['id']}/reject", headers=admin)
    assert client.get("/admin/fuel-price", headers=admin).json()["petrol"]["price_per_l"] == "14.29"


@pytest.mark.parametrize("bad, why", [
    (entry(price=30.0), "outside"),
    (entry(price=7.5), "outside"),
    (entry(price=18.5), "more than 2 MAD"),
    (entry(day=TODAY - timedelta(days=40)), "effective date"),
    (entry(day=TODAY + timedelta(days=10)), "effective date"),
])
def test_out_of_range_is_kept_out(client, bad, why):
    check = run_fuel_check(FakeFuelAgent(reply(bad)))
    assert check.result == "rejected" and why in check.reason
    with database.SessionLocal() as db:
        assert pending(db) == []


def test_sources_must_agree(client):
    disagree = entry(sources=[{"url": URL_A, "quote": "Gasoil à 16,20 DH"}, {"url": URL_B, "quote": "Gasoil à 16,85 DH"}])
    check = run_fuel_check(FakeFuelAgent(reply(disagree)))
    assert check.result == "rejected" and "only 1 source" in check.reason


def test_two_pages_of_one_website_count_once(client):
    same_site = entry(sources=[{"url": URL_A, "quote": "16,20 DH"}, {"url": URL_A + "?page=2", "quote": "16.20 DH"}])
    assert run_fuel_check(FakeFuelAgent(reply(same_site))).result == "rejected"


def test_invented_source_url_is_not_evidence(client):
    # The agent cites URL_B, but never searched or fetched it in this run.
    check = run_fuel_check(FakeFuelAgent(reply(entry(), seen=(URL_A,))))
    assert check.result == "rejected" and "opened in this run" in check.reason


def test_one_fuel_passes_the_other_fails(client):
    check = run_fuel_check(FakeFuelAgent(reply(entry(), entry("petrol", 25.5))))
    assert check.result == "partial" and "petrol" in check.reason
    with database.SessionLocal() as db:
        assert [r.fuel for r in pending(db)] == ["diesel"]


def test_unchanged_price_is_not_proposed_again(client):
    check = run_fuel_check(FakeFuelAgent(reply(entry(price=15.89))))
    assert check.result == "unchanged"
    with database.SessionLocal() as db:
        assert pending(db) == []


def test_cannot_know(client):
    make_admin("nobody@aui.ma")
    check = run_fuel_check(FakeFuelAgent(reply(status="cannot_know")))
    assert check.result == "cannot_know" and "two sources" in check.reason


def test_timeout_retries_then_keeps_the_old_price(client):
    agent = FakeFuelAgent(AgentTimeout(), AgentTimeout())
    check = run_fuel_check(agent)
    assert check.result == "timeout" and agent.calls == 2  # 1 retry by default
    with database.SessionLocal() as db:
        assert pending(db) == [] and db.scalar(select(FuelCheck)).agent_status == "timeout"


def test_not_json_is_a_schema_failure(client):
    check = run_fuel_check(FakeFuelAgent(FuelReply("Diesel is about 16 DH.", set()), FuelReply("still no", set())))
    assert check.result == "schema_fail"


def test_failures_notify_admins(client):
    signup(client, "Ops Admin")
    make_admin("ops.admin@aui.ma")
    run_fuel_check(FakeFuelAgent(reply(entry(price=30.0))))
    with database.SessionLocal() as db:
        n = db.scalar(select(Notification).where(Notification.kind == "fuel.check"))
        assert n.title == "Fuel check: price kept" and "outside" in n.body


def test_agent_off_is_logged(client):
    check = run_fuel_check()  # conftest switches the real agent off
    assert check.result == "disabled"


def test_admin_can_trigger_a_check_and_see_the_log(client):
    admin = signup(client, "Run Admin")
    make_admin("run.admin@aui.ma")
    assert client.post("/admin/fuel-checks", headers=admin).status_code == 202
    checks = client.get("/admin/fuel-checks", headers=admin).json()
    assert checks[0]["result"] == "disabled"


def test_admin_typed_price_is_approved_at_once(client):
    admin = signup(client, "Type Admin")
    make_admin("type.admin@aui.ma")
    r = client.post("/admin/fuel-price", headers=admin,
                    json={"fuel": "petrol", "price_per_l": 14.6, "source": "Afriquia Ifrane, 7 Dec"})
    assert r.json()["petrol"]["price_per_l"] == "14.60" and r.json()["petrol"]["status"] == "approved"
