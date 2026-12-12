"""The price flow on the background worker thread, with a file database (as when running for real)."""

import time

from fastapi.testclient import TestClient

from app import db as database
from app.db import Base
from app.events import bus
from app.main import app
from app.seed import seed
from conftest import car_id, signup, tomorrow


def test_price_ready_through_the_worker(tmp_path, agent, monkeypatch):
    database.init_engine(f"sqlite:///{tmp_path / 'worker.db'}")
    Base.metadata.create_all(database.engine)
    with database.SessionLocal() as db:
        seed(db)
    monkeypatch.setenv("CARPULA_EVENTS_INLINE", "false")
    from app.config import get_settings
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert bus.inline is False
            driver = signup(client, "Worker Driver")
            trip = client.post("/trips", headers=driver, json={
                "origin": "Fez", "destination": "Ifrane", "departure_at": tomorrow(), "seats": 2,
                "car_model_id": car_id(),
            }).json()
            assert trip["status"] == "pricing"
            for _ in range(50):
                notes = client.get("/notifications", headers=driver).json()
                if notes:
                    break
                time.sleep(0.1)
            assert [n["kind"] for n in notes] == ["price.ready"]
            assert client.get(f"/trips/{trip['id']}", headers=driver).json()["status"] == "priced"
    finally:
        get_settings.cache_clear()
        bus.inline = True
        database.engine.dispose()
