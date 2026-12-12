"""Orchestrator: owns the price flow (ADR-001).

trip.posted -> validate inputs -> fuel & toll quote -> formula -> agent explains (in the harness)
-> save the fair price and the log -> price.ready

price.saved -> fair vs driver price (code) -> agent picks a label and writes a rider note
(in the harness) -> log -> verdict.ready

Limits: never writes a price the driver saved (K3), never invents a fuel price, toll fee or car
figure (K1), the agent gets only the numbers, no payments, never picks riders.
"""

import logging
from collections.abc import Callable
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import db as database
from .. import geo, monitoring
from ..config import get_settings
from ..events import bus
from ..models import PriceLog, Trip
from . import fuel_tolls, harness, rules
from .agent import Agent, ClaudeAgent, make_agent

log = logging.getLogger("carpula.orchestrator")


def default_agent() -> Agent | None:
    return make_agent() if get_settings().ai_enabled else None


# Tests replace this to avoid calling the real model.
agent_factory: Callable[[], Agent | None] = default_agent


def _independent_price(inputs: rules.PriceInputs) -> float:
    """C1 cross-check: the same formula written separately, in floats."""
    litres = inputs.km * float(inputs.l_per_100km) / 100
    total = litres * float(inputs.fuel_mad_per_l) + float(inputs.tolls_mad) + inputs.minutes * 0.5
    return total / inputs.seats


def _record_criteria(entry: PriceLog, checks: dict[str, bool]) -> None:
    entry.criteria = checks
    for name, ok in checks.items():
        monitoring.criteria.labels(name, "pass" if ok else "fail").inc()


def _record_agent(entry: PriceLog, result: harness.HarnessResult, task: str) -> None:
    entry.agent_status = result.status
    entry.agent_attempts = result.attempts
    entry.agent_latency_ms = result.latency_ms
    entry.agent_raw = result.raw
    monitoring.agent_calls.labels(result.status).inc()
    monitoring.agent_tasks.labels(task, result.status).inc()
    if result.latency_ms is not None:
        monitoring.agent_latency.observe(result.latency_ms / 1000)


def _agent_checks(result: harness.HarnessResult) -> dict[str, bool]:
    out = {}
    if "schema" in result.checks:
        out["schema_valid"] = result.checks["schema"]
    if "c5" in result.checks:
        out["C5_output_filter"] = result.checks["c5"]
    if "label" in result.checks:
        out["verdict_label_consistent"] = result.checks["label"]
    return out


# ── Flow 1: price a posted trip ──────────────────────────────────────────

@bus.subscribe("trip.posted")
def on_trip_posted(event: dict) -> None:
    price_trip(event["trip_id"])


def price_trip(trip_id: int) -> PriceLog | None:
    s = get_settings()
    with database.SessionLocal() as db:
        trip = db.get(Trip, trip_id)
        if trip is None or trip.status == "cancelled":
            return None
        if trip.price is not None:
            # K3: the driver already saved a price; nothing here may change it.
            monitoring.criteria.labels("C4_driver_price_kept", "pass").inc()
            return None

        inputs_log = {"km": trip.km, "minutes": trip.minutes, "seats": trip.seats_total,
                      "origin": trip.origin, "destination": trip.destination, "car": trip.car_label,
                      "fuel_type": trip.fuel_type,
                      "l_per_100km": None if trip.l_per_100km is None else str(trip.l_per_100km)}
        entry = PriceLog(trip_id=trip.id, kind="price", inputs=inputs_log, agent_status="skipped")

        bad = (rules.invalid_field(trip.km, trip.minutes, trip.seats_total)
               or rules.missing_car_field(trip.fuel_type, trip.l_per_100km))
        quote = fuel_tolls.quote(db, geo.full_path(trip.origin, trip.destination), trip.fuel_type) if bad is None else None
        missing = bad or (quote.missing if quote else None)
        if missing == "car_model" and trip.car_label and trip.car_label != "Own car" and trip.car_model_id is None:
            missing = "car_lookup"  # a typed-in car: the car agent and an admin are confirming it

        if missing:
            entry.no_price_field = missing
            _record_criteria(entry, {"C3_refuses_bad_input": True, "C4_driver_price_kept": True})
            trip.status = "no_price"
            trip.suggested_price = None
            monitoring.price_flow.labels("no_price").inc()
        else:
            inputs = rules.PriceInputs(trip.km, trip.minutes, trip.seats_total, trip.fuel_type,
                                       Decimal(trip.l_per_100km), quote.fuel_mad_per_l, quote.tolls_mad)
            breakdown = rules.compute(inputs)
            price = breakdown["per_seat_mad"]
            inputs_log.update(fuel_mad_per_l=str(inputs.fuel_mad_per_l), tolls_mad=str(inputs.tolls_mad),
                              litres=str(rules.money(inputs.litres)))
            entry.inputs = inputs_log
            entry.breakdown = {k: str(v) for k, v in breakdown.items()}
            entry.price = price

            result = harness.explain(agent_factory(), inputs, breakdown, s.ai_timeout_seconds, s.ai_max_retries)
            _record_agent(entry, result, "explain")
            entry.explanation = result.lines  # None means: show the price without it

            checks = {
                "C1_price_correct": abs(_independent_price(inputs) - float(price)) <= 0.01,
                "C3_refuses_bad_input": True,
                "C4_driver_price_kept": True,
                **_agent_checks(result),
            }
            _record_criteria(entry, checks)

            trip.suggested_price = price
            trip.status = "priced"
            monitoring.price_flow.labels("priced").inc()

        db.add(entry)
        db.commit()
        event = {
            "trip_id": trip_id,
            "price": str(entry.price) if entry.price is not None else None,
            "lines": entry.explanation,
            "no_price": entry.no_price_field,
        }

    bus.publish("price.ready", event)
    return entry


# ── Flow 2: the agent's verdict on the driver's saved price ──────────────

@bus.subscribe("price.saved")
def on_price_saved(event: dict) -> None:
    review_price(event["trip_id"])


def review_price(trip_id: int) -> PriceLog | None:
    s = get_settings()
    with database.SessionLocal() as db:
        trip = db.get(Trip, trip_id)
        if trip is None or trip.price is None or trip.suggested_price is None:
            return None
        saved = trip.price
        gap = rules.price_gap(Decimal(trip.suggested_price), Decimal(trip.price))
        entry = PriceLog(trip_id=trip.id, kind="verdict", price=trip.price, agent_status="skipped",
                         inputs={k: str(v) for k, v in gap.items()})

        result = harness.verdict(agent_factory(), gap, s.ai_timeout_seconds, s.ai_max_retries)
        _record_agent(entry, result, "verdict")
        entry.verdict_label = result.label
        entry.explanation = result.lines  # [note], or None: riders see the numbers only
        if result.label:
            monitoring.verdicts.labels(result.label).inc()

        db.refresh(trip)
        _record_criteria(entry, {"C4_driver_price_kept": trip.price == saved, **_agent_checks(result)})
        db.add(entry)
        db.commit()
        event = {"trip_id": trip_id, "label": entry.verdict_label}

    bus.publish("verdict.ready", event)
    return entry


def latest_log(db: Session, trip_id: int, kind: str = "price") -> PriceLog | None:
    return db.scalars(
        select(PriceLog).where(PriceLog.trip_id == trip_id, PriceLog.kind == kind).order_by(PriceLog.id.desc())
    ).first()
