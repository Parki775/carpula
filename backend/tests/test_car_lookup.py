"""Car agent: proposes a consumption figure, code checks it, an admin approves (no network)."""

import json

from sqlalchemy import select

from app import db as database
from app.agents import gemini_web
from app.agents.car_lookup import run_car_lookup
from app.agents.fuel_watch import FuelReply
from app.models import CarModel, CarProposal
from app.pricing.agent import AgentTimeout
from conftest import make_admin, signup

URL_A = "https://www.dacia.ma/gamme/logan"
URL_B = "https://www.autoplus.ma/fiche/logan"


def fake(l100=4.6, fuel="diesel", seen=(URL_A, URL_B), quote="Consommation mixte : 4,6 l/100 km",
         status="ok", text=None):
    body = text or json.dumps({"status": status, "fuel_type": fuel, "engine": "1.5 dCi 95",
                               "l_per_100km": l100, "sources": [{"url": URL_A, "quote": quote}]})
    return lambda system, user, timeout: FuelReply(text=body, seen_urls=set(seen))


def admin(client):
    h = signup(client, "Car Admin")
    make_admin("car.admin@aui.ma")
    return h


def test_good_figure_waits_for_approval(client):
    p = run_car_lookup("Dacia", "Logan Test", fake())
    assert p.status == "pending" and str(p.l_per_100km) == "4.6" and p.fuel_type == "diesel"
    with database.SessionLocal() as db:  # nothing reaches the car list before an admin says yes
        assert db.scalar(select(CarModel).where(CarModel.model == "Logan Test")) is None


def test_out_of_range_is_rejected(client):
    assert run_car_lookup("Dacia", "Logan Test", fake(l100=45, quote="45 l/100 km")).status == "rejected"


def test_source_not_opened_is_not_evidence(client):
    p = run_car_lookup("Dacia", "Logan Test", fake(seen=("https://elsewhere.ma/x",)))
    assert p.status == "rejected" and "no source" in p.reason


def test_quote_must_show_the_figure(client):
    assert run_car_lookup("Dacia", "Logan Test", fake(quote="Very economical car")).status == "rejected"


def test_cannot_know_and_not_json(client):
    assert run_car_lookup("X", "Y", fake(status="cannot_know")).status == "rejected"
    assert run_car_lookup("X", "Y", fake(text="I think about 5 litres")).agent_status == "schema_fail"


def test_timeout_is_rejected(client):
    def slow(system, user, timeout):
        raise AgentTimeout("slow")
    p = run_car_lookup("X", "Y", slow)
    assert p.status == "rejected" and p.agent_status == "timeout"


def test_admin_approves_and_the_car_appears(client):
    h = admin(client)
    p = run_car_lookup("Dacia", "Logan Test", fake())
    pending = client.get("/admin/car-lookups", headers=h).json()
    assert pending[0]["id"] == p.id and pending[0]["status"] == "pending"
    r = client.post(f"/admin/car-lookups/{p.id}/approve", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    cars = client.get("/admin/car-models", headers=h).json()
    assert any(c["label"] == "Dacia Logan Test" and str(c["l_per_100km"]) == "4.6" for c in cars)
    assert client.post(f"/admin/car-lookups/{p.id}/approve", headers=h).status_code == 409


def test_admin_rejects(client):
    h = admin(client)
    p = run_car_lookup("Dacia", "Logan Test", fake())
    assert client.post(f"/admin/car-lookups/{p.id}/reject", headers=h).json()["status"] == "rejected"
    with database.SessionLocal() as db:
        assert db.scalar(select(CarModel).where(CarModel.model == "Logan Test")) is None


def test_lookup_endpoint_with_ai_off(client):
    r = client.post("/admin/car-lookups", headers=admin(client), json={"make": "Dacia", "model": "Sandero"})
    assert r.status_code == 201 and r.json()["status"] == "rejected" and r.json()["agent_status"] == "disabled"


def test_students_cannot_look_up(client):
    h = signup(client, "Plain Student")
    assert client.post("/admin/car-lookups", headers=h, json={"make": "A", "model": "B"}).status_code == 403


def test_gemini_redirect_links_resolve_to_real_pages():
    class FakeClient:
        def get(self, uri, follow_redirects, timeout):
            import httpx
            return httpx.Response(302, headers={"location": "https://www.dacia.ma/logan"},
                                  request=httpx.Request("GET", uri))
    cand = {"groundingMetadata": {"groundingChunks": [
                {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"}}]},
            "urlContextMetadata": {"urlMetadata": [
                {"retrievedUrl": "https://autoplus.ma/fiche", "urlRetrievalStatus": "URL_RETRIEVAL_STATUS_SUCCESS"},
                {"retrievedUrl": "https://bad.ma/x", "urlRetrievalStatus": "URL_RETRIEVAL_STATUS_ERROR"}]}}
    assert gemini_web.seen_urls_in(cand, FakeClient()) == {"https://www.dacia.ma/logan", "https://autoplus.ma/fiche"}
