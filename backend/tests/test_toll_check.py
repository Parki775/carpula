"""Toll agent: proposes ADM tolls per highway leg, code checks them, an admin approves (no network)."""

import json

from sqlalchemy import select

from app import db as database
from app.agents import toll_check
from app.agents.fuel_watch import FuelReply
from app.agents.toll_check import run_toll_check
from app.models import TollSegment
from app.pricing.agent import AgentTimeout
from conftest import make_admin, signup

ADM = "https://www.adm.co.ma/tarifs"


def fake(tolls, seen=(ADM,)):
    body = json.dumps({"status": "ok", "tolls": tolls})
    return lambda system, user, timeout: FuelReply(text=body, seen_urls=set(seen))


def leg(a, b, mad, quote=None):
    return {"from": a, "to": b, "toll_mad": mad, "sources": [{"url": ADM, "quote": quote or f"{a} - {b} : {mad} DH"}]}


def toll(a, b):
    with database.SessionLocal() as db:
        return db.scalar(select(TollSegment).where(TollSegment.from_place == a, TollSegment.to_place == b))


def test_good_toll_waits_for_approval(client):
    out = run_toll_check(fake([leg("Casablanca", "Rabat", 24.5)]))
    assert [(p.from_place, p.status, str(p.toll_mad)) for p in out] == [("Casablanca", "pending", "24.50")]
    assert str(toll("Casablanca", "Rabat").toll_mad) == "23.00"  # unchanged until an admin approves


def test_checks_reject_bad_figures(client):
    out = run_toll_check(fake([leg("Casablanca", "Rabat", 900, "900 DH"),
                               leg("Agadir", "Marrakech", 85, "a very fair toll"),
                               leg("Tangier", "Ksar El Kebir", 26, "26 DH")], seen=("https://other.ma",)))
    assert all(p.status == "rejected" for p in out) and len(out) == 3


def test_unknown_or_non_highway_legs_are_ignored(client):
    out = run_toll_check(fake([leg("Fez", "Ifrane", 10), leg("Paris", "Lyon", 30)]))
    assert out == []


def test_unchanged_toll_is_not_proposed(client):
    assert run_toll_check(fake([leg("Casablanca", "Rabat", 23)])) == []


def test_agent_off_or_timeout_is_logged(client):
    assert run_toll_check()[0].agent_status == "disabled"

    def slow(system, user, timeout):
        raise AgentTimeout("slow")
    assert run_toll_check(slow)[0].agent_status == "timeout"


def test_admin_approves_and_table_updates(client):
    h = signup(client, "Toll Admin")
    make_admin("toll.admin@aui.ma")
    p = run_toll_check(fake([leg("Casablanca", "Rabat", 24.5)]))[0]
    rows = client.get("/admin/toll-proposals", headers=h).json()
    assert rows[0]["id"] == p.id and rows[0]["status"] == "pending"
    assert client.post(f"/admin/toll-proposals/{p.id}/approve", headers=h).json()["status"] == "approved"
    seg = toll("Casablanca", "Rabat")
    assert str(seg.toll_mad) == "24.50" and "toll agent" in seg.source
    assert client.post(f"/admin/toll-proposals/{p.id}/approve", headers=h).status_code == 409


def test_admin_rejects_and_endpoint_runs(client, monkeypatch):
    h = signup(client, "Toll Admin")
    make_admin("toll.admin@aui.ma")
    monkeypatch.setattr(toll_check, "agent_factory", lambda: fake([leg("Casablanca", "Rabat", 24.5)]))
    rows = client.post("/admin/toll-checks", headers=h).json()
    assert rows[0]["status"] == "pending"
    assert client.post(f"/admin/toll-proposals/{rows[0]['id']}/reject", headers=h).json()["status"] == "rejected"
    assert str(toll("Casablanca", "Rabat").toll_mad) == "23.00"
