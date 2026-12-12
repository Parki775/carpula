import json
import os
from datetime import datetime, timedelta

os.environ["CARPULA_DATABASE_URL"] = "sqlite://"
os.environ["CARPULA_EVENTS_INLINE"] = "true"
os.environ["CARPULA_JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db as database  # noqa: E402
from app.db import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.pricing import orchestrator  # noqa: E402
from app.seed import seed  # noqa: E402


class FakeAgent:
    """Stands in for the LLM: returns whatever the test queues up, else a correct reply."""

    def __init__(self) -> None:
        self.replies: list = []
        self.calls = 0
        self.tasks: list[str] = []

    def __call__(self, system, user, schema, timeout):
        self.calls += 1
        task = "verdict" if "label" in schema["properties"] else "explain"
        self.tasks.append(task)
        inp = json.loads(user)
        reply = self.replies.pop(0) if self.replies else (self.good_verdict(inp) if task == "verdict" else self.good(inp))
        if isinstance(reply, Exception):
            raise reply
        return reply

    @staticmethod
    def good(inp: dict) -> str:
        return json.dumps({"status": "ok", "missing": "", "lines": [
            f"Fuel: {inp['km']} km x {inp['l_per_100km']} L/100km = {inp['litres']} L x {inp['fuel_mad_per_l']} MAD/L"
            f" = {inp['fuel_mad']} MAD.",
            f"Tolls: {inp['tolls_mad']} MAD of highway tolls.",
            f"Time: {inp['minutes']} minutes x 0.5 MAD = {inp['time_mad']} MAD.",
            f"Trip: {inp['trip_mad']} MAD in total.",
            f"Per seat: {inp['trip_mad']} MAD / {inp['seats']} seats = {inp['per_seat_mad']} MAD.",
        ]})

    @staticmethod
    def good_verdict(inp: dict) -> str:
        from decimal import Decimal

        from app.pricing.rules import label_for

        pct = Decimal(inp["difference_pct"])
        return json.dumps({"status": "ok", "missing": "", "label": label_for(pct), "note": (
            f"The driver asks {inp['driver_price_mad']} MAD, {abs(Decimal(inp['difference_mad']))} MAD "
            f"({abs(pct)}%) {'below' if pct < 0 else 'above'} the fair price of {inp['fair_price_mad']} MAD.")})


@pytest.fixture
def agent():
    fake = FakeAgent()
    orchestrator.agent_factory = lambda: fake
    yield fake
    orchestrator.agent_factory = orchestrator.default_agent


@pytest.fixture(autouse=True)
def no_real_fuel_agent():
    """No test may reach the web: the fuel agent is off unless a test passes a fake one."""
    from app.agents import fuel_watch

    from app.agents import car_lookup

    fuel_watch.agent_factory = lambda: None
    car_lookup.agent_factory = lambda: None
    from app.agents import toll_check

    toll_check.agent_factory = lambda: None
    yield
    toll_check.agent_factory = toll_check.make_toll_agent
    fuel_watch.agent_factory = fuel_watch.default_agent
    car_lookup.agent_factory = car_lookup.make_car_agent


@pytest.fixture
def client(agent):
    database.init_engine("sqlite://")
    Base.metadata.create_all(database.engine)
    with database.SessionLocal() as db:
        seed(db)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(database.engine)


def signup(client, name: str) -> dict:
    email = name.lower().replace(" ", ".") + "@aui.ma"
    r = client.post("/auth/register", json={"email": email, "name": name, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_admin(email: str) -> None:
    from app.models import User

    with database.SessionLocal() as db:
        db.query(User).filter_by(email=email).update({"role": "admin"})
        db.commit()


def car_id(label: str = "Dacia Logan 1.5 dCi 95") -> int:
    from sqlalchemy import select

    from app.models import CarModel

    with database.SessionLocal() as db:
        return next(c.id for c in db.scalars(select(CarModel)) if c.label == label)


def tomorrow(hour: int = 14) -> str:
    return (datetime.now() + timedelta(days=1)).replace(hour=hour, minute=30, second=0, microsecond=0).isoformat()
