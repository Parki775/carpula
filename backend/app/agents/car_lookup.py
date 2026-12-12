"""Car agent: looks up a car model's fuel consumption on the web and proposes it for an admin.

    run_car_lookup(make, model) -> CarProposal (pending, or rejected with the reason)

Flow: agent with web search (fixed prompt, timeout, retries, schema check) -> code checks the
figure -> a `pending` proposal -> an admin approves (adds or updates the car model) or rejects
it in the console. Pricing only reads car_models, so the agent never changes a price by itself.

Code checks:
  - 2.5 <= consumption <= 20 L/100 km
  - at least one source the agent actually opened in this run quotes the figure (within 0.1)
"""

import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, Field, ValidationError

from .. import db as database
from ..config import get_settings
from ..models import CarProposal
from ..pricing.agent import AgentError, AgentRefused, AgentTimeout
from .fuel_watch import ClaudeFuelAgent, FuelReply, SourceOut, _host, _json_part, _norm, _numbers

log = logging.getLogger("carpula.car_lookup")

MIN_L100, MAX_L100 = Decimal("2.5"), Decimal("20")
AGREE_WITHIN = Decimal("0.1")
MIN_SOURCES = 1

SYSTEM_PROMPT = """\
You look up a car's official fuel consumption for a student carpool app in Morocco.

Search the web for the maker's combined fuel consumption (WLTP, or NEDC if WLTP is not published)
of the car model you are given, as sold in Morocco or Europe, in litres per 100 km, and whether it
runs on diesel or petrol. If several engines exist, choose the most common engine for that model in
Morocco and say which one in "engine".

Give at least one source, ideally two from different websites. For each source give the exact URL
you searched or opened and a short quote copied from that page that contains the consumption figure.

Only report a figure you found on the pages. Never estimate or average. If you cannot find it,
set status to "cannot_know".

Answer with one JSON object and nothing else, in this shape:
{"status": "ok" | "cannot_know", "fuel_type": "diesel" | "petrol", "engine": "...",
 "l_per_100km": number, "sources": [{"url": "...", "quote": "..."}]}
"""


class CarReplyOut(BaseModel):
    status: Literal["ok", "cannot_know"]
    fuel_type: Literal["diesel", "petrol"] | None = None
    engine: str | None = Field(default=None, max_length=120)
    l_per_100km: Decimal | None = None
    sources: list[SourceOut] = []


class CarAgent(Protocol):
    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        ...


class GeminiCarAgent:
    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        from .gemini_web import search

        car = user.split("Car: ", 1)[-1].split(". Find", 1)[0]
        reply = search(system, user, timeout, queries=[f"{car} fiche technique consommation",
                                                       f"{car} fuel consumption specs"])
        return FuelReply(text=reply.text, seen_urls=reply.seen_urls)


def make_car_agent() -> CarAgent | None:
    s = get_settings()
    if not s.ai_enabled:
        return None
    return GeminiCarAgent() if s.ai_provider.strip().lower() == "gemini" else ClaudeFuelAgent()


agent_factory = make_car_agent  # tests swap this out so nothing reaches the web


@dataclass
class CarLookupResult:
    status: str  # ok | cannot_know | schema_fail | timeout | refused | error | disabled
    reply: CarReplyOut | None = None
    seen_urls: set[str] | None = None
    latency_ms: int | None = None
    raw: str | None = None


def ask(agent: CarAgent | None, make: str, model: str, timeout: float, max_retries: int) -> CarLookupResult:
    if agent is None:
        return CarLookupResult(status="disabled")
    user = f"Car: {make} {model}. Find its combined fuel consumption in L/100 km and its fuel type."
    started = time.monotonic()
    result = CarLookupResult(status="error")
    for _ in range(max_retries + 1):
        try:
            reply = agent(SYSTEM_PROMPT, user, timeout)
        except AgentTimeout:
            result.status = "timeout"
            continue
        except AgentRefused:
            result.status = "refused"
            break
        except AgentError as e:
            result.status, result.raw = "error", str(e)
            if e.retryable:
                continue
            break
        result.raw, result.seen_urls = reply.text, reply.seen_urls
        try:
            out = CarReplyOut.model_validate_json(_json_part(reply.text))
        except ValidationError:
            result.status = "schema_fail"
            continue
        result.reply = out
        result.status = "ok" if out.status == "ok" and out.l_per_100km is not None and out.fuel_type else "cannot_know"
        break
    result.latency_ms = int((time.monotonic() - started) * 1000)
    return result


def check_car(out: CarReplyOut, seen_urls: set[str]) -> str | None:
    """Why this figure can't be proposed, or None when every check passes."""
    value = out.l_per_100km
    if value is None or not MIN_L100 <= value <= MAX_L100:
        return f"{value} L/100 km is outside {MIN_L100}-{MAX_L100}"
    seen = {_norm(u) for u in seen_urls}
    hosts = {_host(s.url) for s in out.sources
             if _norm(s.url) in seen and any(abs(n - value) <= AGREE_WITHIN for n in _numbers(s.quote))}
    if len(hosts) < MIN_SOURCES:
        return f"no source opened in this run shows {value} L/100 km"
    return None


def run_car_lookup(make: str, model: str, agent: CarAgent | None = None) -> CarProposal:
    s = get_settings()
    make, model = make.strip(), model.strip()
    result = ask(agent if agent is not None else agent_factory(), make, model,
                 s.fuel_ai_timeout_seconds, s.fuel_ai_max_retries)
    out = result.reply
    reason = None
    if result.status != "ok":
        reason = {"cannot_know": "The agent couldn't find this car's consumption.",
                  "disabled": "The AI is switched off (CARPULA_AI_ENABLED)."}.get(
            result.status, f"The agent call ended with: {result.status}."
            + (f" {result.raw[:200]}" if result.status == "error" and result.raw else ""))
    else:
        reason = check_car(out, result.seen_urls or set())

    with database.SessionLocal() as db:
        p = CarProposal(
            make=make, model=model,
            fuel_type=out.fuel_type if out else None,
            l_per_100km=out.l_per_100km.quantize(Decimal("0.1")) if out and out.l_per_100km is not None
            and MIN_L100 <= out.l_per_100km <= MAX_L100 else None,
            sources=[src.model_dump() for src in out.sources] if out else None,
            status="rejected" if reason else "pending", reason=(reason or "")[:500],
            agent_status=result.status, agent_latency_ms=result.latency_ms,
            agent_raw=(result.raw or "")[:20000] or None,
        )
        if out and out.engine and not reason:
            p.reason = f"Engine: {out.engine}"[:500]
        db.add(p)
        db.commit()
        db.refresh(p)
    log.info("car lookup #%s %s %s: %s %s", p.id, make, model, p.status, p.reason)
    return p


# ── Drivers whose car isn't listed ─────────────────────────────────────────

def find_listed_car(db, make: str, model: str):
    """The active car model with this make and model (any letter case), if the list has it."""
    from sqlalchemy import func, select

    from ..models import CarModel

    return db.scalar(select(CarModel).where(func.lower(CarModel.make) == make.strip().lower(),
                                            func.lower(CarModel.model) == model.strip().lower(),
                                            CarModel.active.is_(True)))


def waiting_trips(db, label: str):
    """Trips posted with this typed-in car that have no consumption yet and no saved price."""
    from sqlalchemy import func, select

    from ..models import Trip

    return list(db.scalars(select(Trip).where(
        Trip.car_model_id.is_(None), Trip.l_per_100km.is_(None), Trip.price.is_(None),
        func.lower(Trip.car_label) == label.strip().lower(), Trip.status.in_(("no_price", "pricing")))))


def attach_car(db, car) -> list[int]:
    """Give the waiting trips this (approved) car's figures. The caller commits, then reprices."""
    ids = []
    for trip in waiting_trips(db, car.label):
        trip.car_model_id, trip.car_label = car.id, car.label
        trip.fuel_type, trip.l_per_100km = car.fuel_type, car.l_per_100km
        trip.status = "pricing"
        ids.append(trip.id)
    return ids


def reprice(trip_ids: list[int]) -> None:
    from ..events import bus
    from ..models import Trip

    with database.SessionLocal() as db:
        for tid in trip_ids:
            t = db.get(Trip, tid)
            if t is not None:
                bus.publish("trip.posted", {"trip_id": t.id, "km": t.km, "minutes": t.minutes, "seats": t.seats_total})


def lookup_for_driver(make: str, model: str, driver_id: int) -> None:
    """Runs after a driver posts with a car that isn't listed: look it up, then tell the admins
    (approve) or, if nothing was found, the driver and the admins (add it by hand)."""
    from sqlalchemy import func, select

    from ..models import Notification, User

    with database.SessionLocal() as db:
        already = db.scalar(select(CarProposal.id).where(
            func.lower(CarProposal.make) == make.lower(), func.lower(CarProposal.model) == model.lower(),
            CarProposal.status == "pending"))
    if already:
        return
    p = run_car_lookup(make, model)
    label = f"{p.make} {p.model}"
    with database.SessionLocal() as db:
        admins = list(db.scalars(select(User.id).where(User.role == "admin")))
        if p.status == "pending":
            for a in admins:
                db.add(Notification(user_id=a, kind="car.lookup", title="Car to approve",
                                    body=f"{label}: {p.l_per_100km} L/100 km {p.fuel_type}, found by the car agent. "
                                         "Check the sources under Car models."[:500]))
        else:
            for a in admins:
                db.add(Notification(user_id=a, kind="car.lookup", title="Car to add by hand",
                                    body=f"A driver posted with a {label}; the car agent couldn't confirm its "
                                         f"consumption ({p.reason}). Add it under Car models."[:500]))
            db.add(Notification(user_id=driver_id, kind="car.lookup", title="Your car needs a check",
                                body=f"We couldn't find the {label}'s fuel consumption automatically. An admin "
                                     "will add it, and your ride gets its price then."[:500]))
        db.commit()
