"""Toll agent: looks up the ADM highway toll for each highway leg and proposes it for an admin.

    run_toll_check() -> list[TollProposal]   (pending, or rejected with the reason)

Flow: agent with web search (fixed prompt, timeout, retries, schema check) -> code checks each
figure -> `pending` proposals -> an admin approves (updates the toll table, then waiting trips are
priced again) or rejects them. Pricing only reads toll_segments, so the agent never changes a
price by itself.

Code checks, per leg:
  - only highway legs that are in the toll table
  - 1 <= toll <= 200 MAD
  - at least one source the agent actually opened in this run quotes the figure (within 0.5 MAD)
  - a figure equal to the current toll is "unchanged" and not proposed again
"""

import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from .. import db as database
from ..config import get_settings
from ..models import TollProposal, TollSegment
from ..pricing.agent import AgentError, AgentRefused, AgentTimeout
from .fuel_watch import ClaudeFuelAgent, FuelReply, SourceOut, _host, _json_part, _norm, _numbers

log = logging.getLogger("carpula.toll_check")

MIN_TOLL, MAX_TOLL = Decimal("1"), Decimal("200")
AGREE_WITHIN = Decimal("0.5")
MIN_SOURCES = 1

SYSTEM_PROMPT = """\
You look up highway toll fees in Morocco (Autoroutes du Maroc, ADM) for a student carpool app.

You get a list of highway legs, each between two places. For each leg, find the toll a normal car
(class 1, "véhicule léger") pays to drive the highway between those two places, in MAD, on the
current ADM tariff. If a leg ends at a city without its own toll station, use the nearest station.

For each leg you report, give at least one source: the exact URL you searched or opened and a short
quote copied from that page that contains the amount.

Only report an amount you found on the pages. Never estimate, add up or split amounts yourself.
Leave out any leg you can't find. If you find none, set status to "cannot_know".

Answer with one JSON object and nothing else, in this shape:
{"status": "ok" | "cannot_know",
 "tolls": [{"from": "...", "to": "...", "toll_mad": number, "sources": [{"url": "...", "quote": "..."}]}]}
"""


class TollOut(BaseModel):
    from_: str = Field(alias="from")
    to: str
    toll_mad: Decimal
    sources: list[SourceOut] = []


class TollReplyOut(BaseModel):
    status: str
    tolls: list[TollOut] = []


class TollAgent(Protocol):
    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        ...


class GeminiTollAgent:
    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        from .gemini_web import search

        reply = search(system, user, timeout, queries=["Autoroutes du Maroc tarifs peage vehicule leger",
                                                       "prix peage autoroute Maroc Casablanca Rabat Fes Tanger Agadir"],
                       start_urls=["https://www.adm.co.ma"])
        return FuelReply(text=reply.text, seen_urls=reply.seen_urls)


def make_toll_agent() -> TollAgent | None:
    s = get_settings()
    if not s.ai_enabled:
        return None
    return GeminiTollAgent() if s.ai_provider.strip().lower() == "gemini" else ClaudeFuelAgent()


agent_factory = make_toll_agent  # tests swap this out so nothing reaches the web


@dataclass
class TollLookupResult:
    status: str  # ok | cannot_know | schema_fail | timeout | refused | error | disabled
    reply: TollReplyOut | None = None
    seen_urls: set[str] | None = None
    latency_ms: int | None = None
    raw: str | None = None


def ask(agent: TollAgent | None, legs: list[tuple[str, str]], timeout: float, max_retries: int) -> TollLookupResult:
    if agent is None:
        return TollLookupResult(status="disabled")
    user = "Highway legs:\n" + "\n".join(f"- {a} -> {b}" for a, b in legs)
    started = time.monotonic()
    result = TollLookupResult(status="error")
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
            out = TollReplyOut.model_validate_json(_json_part(reply.text))
        except ValidationError:
            result.status = "schema_fail"
            continue
        result.reply = out
        result.status = "ok" if out.status == "ok" and out.tolls else "cannot_know"
        break
    result.latency_ms = int((time.monotonic() - started) * 1000)
    return result


def check_toll(t: TollOut, seen_urls: set[str]) -> str | None:
    """Why this toll can't be proposed, or None when every check passes."""
    if not MIN_TOLL <= t.toll_mad <= MAX_TOLL:
        return f"{t.toll_mad} MAD is outside {MIN_TOLL}-{MAX_TOLL}"
    seen = {_norm(u) for u in seen_urls}
    hosts = {_host(s.url) for s in t.sources
             if _norm(s.url) in seen and any(abs(n - t.toll_mad) <= AGREE_WITHIN for n in _numbers(s.quote))}
    if len(hosts) < MIN_SOURCES:
        return f"no source opened in this run shows {t.toll_mad} MAD"
    return None


def _key(place: str) -> str:
    return place.strip().lower().split("(")[0].strip()


def run_toll_check(agent: TollAgent | None = None) -> list[TollProposal]:
    s = get_settings()
    with database.SessionLocal() as db:
        legs = {(_key(t.from_place), _key(t.to_place)): (t.id, t.from_place, t.to_place, t.toll_mad)
                for t in db.scalars(select(TollSegment).where(TollSegment.highway.is_(True)))}
        pending = set(db.scalars(select(TollProposal.segment_id).where(TollProposal.status == "pending")))
    if not legs:
        return []
    result = ask(agent if agent is not None else agent_factory(), [(v[1], v[2]) for v in legs.values()],
                 s.fuel_ai_timeout_seconds, s.fuel_ai_max_retries)

    out: list[TollProposal] = []
    with database.SessionLocal() as db:
        if result.status != "ok":
            reason = {"cannot_know": "The agent couldn't find the tolls.",
                      "disabled": "The AI is switched off (CARPULA_AI_ENABLED)."}.get(
                result.status, f"The agent call ended with: {result.status}."
                + (f" {result.raw[:200]}" if result.status == "error" and result.raw else ""))
            out.append(TollProposal(from_place="-", to_place="-", status="rejected", reason=reason[:500],
                                    agent_status=result.status, agent_latency_ms=result.latency_ms))
        else:
            done = set()
            for t in result.reply.tolls:
                k = (_key(t.from_), _key(t.to))
                leg = legs.get(k) or legs.get((k[1], k[0]))
                if leg is None or leg[0] in done:
                    continue
                done.add(leg[0])
                seg_id, a, b, current = leg
                why = check_toll(t, result.seen_urls or set())
                if why is None and current is not None and t.toll_mad == current:
                    continue  # unchanged
                if why is None and seg_id in pending:
                    continue  # one proposal per leg waits at a time
                out.append(TollProposal(segment_id=seg_id, from_place=a, to_place=b, toll_mad=t.toll_mad,
                                        sources=[src.model_dump() for src in t.sources],
                                        status="rejected" if why else "pending", reason=(why or "")[:500],
                                        agent_status=result.status, agent_latency_ms=result.latency_ms))
        for p in out:
            db.add(p)
        db.commit()
        for p in out:
            db.refresh(p)
            db.expunge(p)
    log.info("toll check: %s", [(p.from_place, p.to_place, str(p.toll_mad), p.status) for p in out])
    return out


def reprice_waiting() -> None:
    """After a toll changes: price again every trip still waiting for a price."""
    from ..events import bus
    from ..models import Trip

    with database.SessionLocal() as db:
        trips = list(db.scalars(select(Trip).where(Trip.status == "no_price", Trip.price.is_(None))))
        for t in trips:
            t.status = "pricing"
        db.commit()
        for t in trips:
            bus.publish("trip.posted", {"trip_id": t.id, "km": t.km, "minutes": t.minutes, "seats": t.seats_total})
