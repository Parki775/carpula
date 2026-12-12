"""Fuel price agent: once a day, looks up Morocco's diesel and petrol pump prices on the web and
proposes them for an admin to approve.

    run_fuel_check() -> FuelCheck row

Flow: Claude with web search (inside the harness: fixed prompt, timeout, retries, schema check)
-> code checks each proposed price -> passing prices are saved as `pending` fuel_prices rows
-> an admin approves or rejects them in the console. Pricing reads only `approved` rows, so the
agent can never change a trip price by itself (K1).

Code checks, per fuel:
  - 8 <= price <= 25 MAD/L
  - at most 2 MAD away from the last approved price
  - effective date within the last 20 days (and not in the future)
  - at least 2 sources on different websites agree within 0.10 MAD: each source's URL must be a
    page Claude actually searched or fetched in this run, and its quote must contain the price
A price equal to the current approved one is "unchanged" and not proposed again.
"""

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal, Protocol
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import anthropic
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from .. import db as database
from .. import monitoring
from ..config import get_settings
from ..models import FuelCheck, FuelPrice, Notification, User
from ..pricing.agent import AgentError, AgentRefused, AgentTimeout
from ..pricing.fuel_tolls import latest_fuel_price

log = logging.getLogger("carpula.fuel_watch")

MIN_PRICE, MAX_PRICE = Decimal("8"), Decimal("25")
MAX_CHANGE = Decimal("2")
AGREE_WITHIN = Decimal("0.10")
MAX_AGE_DAYS = 20
MIN_SOURCES = 2
FUELS = ("diesel", "petrol")

SYSTEM_PROMPT = """\
You look up today's retail pump prices for fuel in Morocco, for a student carpool app.

Search the web for the current price per litre of diesel (gasoil) and petrol (essence sans plomb)
at Moroccan pumps, preferring Casablanca prices and recent news or price-tracking pages. Prices
in Morocco change on the 1st and 16th of the month.

For each fuel you report, give the price in MAD per litre, the date the price took effect, and
at least two sources from different websites. For each source give the exact URL you searched
or fetched and a short quote copied from that page that contains the price.

Only report a price you found on the pages. Never estimate, average or convert a price. If you
cannot find a fuel's current price on two sources, leave that fuel out. If you find neither,
set status to "cannot_know".

Answer with one JSON object and nothing else, in this shape:
{"status": "ok" | "cannot_know",
 "prices": [{"fuel": "diesel" | "petrol", "price_mad_per_l": number, "effective_date": "YYYY-MM-DD",
             "sources": [{"url": "...", "quote": "..."}]}]}
"""


# ── Output schema (checked by pydantic: the web search call returns plain text) ─────────

class SourceOut(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    quote: str = Field(min_length=3, max_length=400)


class PriceOut(BaseModel):
    fuel: Literal["diesel", "petrol"]
    price_mad_per_l: Decimal
    effective_date: date
    sources: list[SourceOut]


class FuelReplyOut(BaseModel):
    status: Literal["ok", "cannot_know"]
    prices: list[PriceOut] = []


# ── The agent ────────────────────────────────────────────────────────────

@dataclass
class FuelReply:
    text: str  # the model's final text (should be the JSON object)
    seen_urls: set[str]  # every page web search returned or web fetch read in this run


class FuelAgent(Protocol):
    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        """Raises AgentTimeout, AgentError or AgentRefused."""
        ...


class ClaudeFuelAgent:
    """Claude with the web search and web fetch tools. The basic tool versions are used so the
    search results come back in the response, where code can check the cited URLs."""

    TOOLS = [
        {"type": "web_search_20250305", "name": "web_search", "max_uses": 6},
        {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 6},
    ]
    MAX_CONTINUES = 3  # a long server-side tool turn can pause; resume it this many times

    def __init__(self, model: str | None = None) -> None:
        self.model = model or get_settings().ai_model
        self.client = anthropic.Anthropic(max_retries=0)

    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        messages: list = [{"role": "user", "content": user}]
        seen: set[str] = set()
        deadline = time.monotonic() + timeout
        try:
            for _ in range(self.MAX_CONTINUES + 1):
                left = deadline - time.monotonic()
                if left <= 0:
                    raise AgentTimeout("fuel agent ran out of time")
                response = self.client.with_options(timeout=left).beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=system,
                    messages=messages,
                    tools=self.TOOLS,
                    output_config={"effort": "medium"},
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
                seen |= _urls_in(response.content)
                if response.stop_reason == "pause_turn":
                    messages.append({"role": "assistant", "content": response.content})
                    continue
                break
        except anthropic.APITimeoutError as e:
            raise AgentTimeout(str(e)) from e
        except anthropic.APIConnectionError as e:
            raise AgentError(f"connection: {e}", retryable=True) from e
        except anthropic.RateLimitError as e:
            raise AgentError(f"rate limited: {e.message}", retryable=True) from e
        except anthropic.APIStatusError as e:
            raise AgentError(f"{e.status_code}: {e.message}", retryable=e.status_code >= 500) from e
        except anthropic.AnthropicError as e:
            raise AgentError(str(e), retryable=False) from e
        except (TypeError, ValueError) as e:  # e.g. no credentials: the SDK raises before sending
            raise AgentError(f"{type(e).__name__}: {e}", retryable=False) from e

        if response.stop_reason == "refusal":
            raise AgentRefused(getattr(response.stop_details, "category", None) or "refused")
        if response.stop_reason == "pause_turn":
            raise AgentTimeout("still searching after the resume limit")
        # With citations the answer can be split over several text blocks: join them.
        text = "".join(b.text for b in response.content if b.type == "text")
        if not text.strip():
            raise AgentError(f"no text in response (stop_reason={response.stop_reason})", retryable=True)
        return FuelReply(text=text, seen_urls=seen)


class GeminiFuelAgent:
    """Gemini with Google Search and URL reading (free tier works). Same checks as Claude's run."""

    def __call__(self, system: str, user: str, timeout: float) -> FuelReply:
        from .gemini_web import search

        reply = search(system, user, timeout, queries=self.QUERIES, start_urls=self.START_URLS)
        return FuelReply(text=reply.text, seen_urls=reply.seen_urls)

    QUERIES = ["prix gasoil Maroc aujourd'hui dirhams litre", "prix essence sans plomb Maroc aujourd'hui dirhams"]
    START_URLS = ["https://www.globalpetrolprices.com/Morocco/diesel_prices/",
                  "https://www.globalpetrolprices.com/Morocco/gasoline_prices/"]


def make_fuel_agent() -> FuelAgent:
    """The fuel agent for CARPULA_AI_PROVIDER ("claude" or "gemini")."""
    if get_settings().ai_provider.strip().lower() == "gemini":
        return GeminiFuelAgent()
    return ClaudeFuelAgent()


def _urls_in(content) -> set[str]:
    urls: set[str] = set()
    for block in content:
        if block.type == "web_search_tool_result" and isinstance(block.content, list):
            urls |= {r.url for r in block.content if getattr(r, "url", None)}
        elif block.type == "web_fetch_tool_result" and getattr(block.content, "url", None):
            urls.add(block.content.url)
    return urls


# ── Harness ──────────────────────────────────────────────────────────────

@dataclass
class FuelHarnessResult:
    status: str  # ok | cannot_know | schema_fail | timeout | refused | error | disabled
    reply: FuelReplyOut | None = None
    seen_urls: set[str] = field(default_factory=set)
    attempts: int = 0
    latency_ms: int | None = None
    raw: str | None = None


def _json_part(text: str) -> str:
    """The JSON object in the reply, without code fences or text around it."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start >= 0 and end > start else text


def ask(agent: FuelAgent | None, today: date, timeout: float, max_retries: int) -> FuelHarnessResult:
    if agent is None:
        return FuelHarnessResult(status="disabled")
    user = f"Today is {today.isoformat()}. Find the current pump prices for diesel and petrol in Morocco."
    started = time.monotonic()
    result = FuelHarnessResult(status="error")
    for attempt in range(1, max_retries + 2):
        result.attempts = attempt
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
            out = FuelReplyOut.model_validate_json(_json_part(reply.text))
        except ValidationError:
            result.status = "schema_fail"
            continue
        result.reply = out
        result.status = "cannot_know" if out.status == "cannot_know" or not out.prices else "ok"
        break
    result.latency_ms = int((time.monotonic() - started) * 1000)
    return result


# ── Code checks ──────────────────────────────────────────────────────────

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _norm(url: str) -> str:
    parts = urlsplit(url.strip())
    return (parts.netloc.lower().removeprefix("www.") + parts.path.rstrip("/")).lower()


def _host(url: str) -> str:
    return urlsplit(url.strip()).netloc.lower().removeprefix("www.")


def _numbers(text: str) -> list[Decimal]:
    out = []
    for token in NUMBER.findall(text):
        try:
            out.append(Decimal(token.replace(",", ".")))
        except InvalidOperation:
            pass
    return out


def check_price(p: PriceOut, last: Decimal | None, seen_urls: set[str], today: date) -> str | None:
    """Why this proposed price can't be proposed, or None when every check passes."""
    price = p.price_mad_per_l
    if not MIN_PRICE <= price <= MAX_PRICE:
        return f"{p.fuel}: {price} MAD/L is outside {MIN_PRICE}-{MAX_PRICE}"
    if last is not None and abs(price - last) > MAX_CHANGE:
        return f"{p.fuel}: {price} MAD/L is more than {MAX_CHANGE} MAD from the current {last}"
    if p.effective_date > today + timedelta(days=1) or (today - p.effective_date).days > MAX_AGE_DAYS:
        return f"{p.fuel}: effective date {p.effective_date} is not within the last {MAX_AGE_DAYS} days"
    seen = {_norm(u) for u in seen_urls}
    hosts = set()
    for s in p.sources:
        if _norm(s.url) not in seen:
            continue  # a page the agent never opened in this run: not evidence
        if any(abs(n - price) <= AGREE_WITHIN for n in _numbers(s.quote)):
            hosts.add(_host(s.url))
    if len(hosts) < MIN_SOURCES:
        return (f"{p.fuel}: only {len(hosts)} source(s) on different websites, opened in this run, "
                f"show {price} MAD/L (need {MIN_SOURCES})")
    return None


# ── The run ──────────────────────────────────────────────────────────────

def default_agent() -> FuelAgent | None:
    return make_fuel_agent() if get_settings().ai_enabled else None


agent_factory: Callable[[], FuelAgent | None] = default_agent


def _today() -> date:
    return datetime.now(ZoneInfo(get_settings().timezone)).date()


def _notify_admins(db, title: str, body: str) -> None:
    for admin_id in db.scalars(select(User.id).where(User.role == "admin")):
        db.add(Notification(user_id=admin_id, kind="fuel.check", title=title, body=body[:500]))


def run_fuel_check(agent: FuelAgent | None = None) -> FuelCheck:
    s = get_settings()
    today = _today()
    result = ask(agent if agent is not None else agent_factory(), today,
                 s.fuel_ai_timeout_seconds, s.fuel_ai_max_retries)

    with database.SessionLocal() as db:
        check = FuelCheck(agent_status=result.status, agent_attempts=result.attempts,
                          agent_latency_ms=result.latency_ms, agent_raw=(result.raw or "")[:20000] or None,
                          proposal=json.loads(result.reply.model_dump_json()) if result.reply else None)
        proposed, reasons, unchanged = [], [], []

        if result.status != "ok":
            check.result = result.status  # cannot_know | timeout | schema_fail | refused | error | disabled
            reasons.append({"cannot_know": "The agent couldn't find current prices on two sources.",
                            "disabled": "The AI is switched off (CARPULA_AI_ENABLED)."}.get(
                result.status, f"The agent call ended with: {result.status}."
                + (f" {result.raw[:200]}" if result.status == "error" and result.raw else "")))
        else:
            done: set[str] = set()
            for p in result.reply.prices:
                if p.fuel in done:
                    reasons.append(f"{p.fuel}: reported twice, kept the first")
                    continue
                done.add(p.fuel)
                current = latest_fuel_price(db, p.fuel)
                last = current.price_per_l if current else None
                why = check_price(p, last, result.seen_urls, today)
                if why:
                    reasons.append(why)
                elif last is not None and p.price_mad_per_l == last:
                    unchanged.append(p.fuel)
                else:
                    proposed.append(p)
            check.result = ("proposed" if proposed and not reasons else "partial" if proposed
                            else "unchanged" if unchanged and not reasons else "rejected")

        check.reason = "; ".join(str(r) for r in reasons)[:500]
        db.add(check)
        db.flush()
        for p in proposed:
            db.add(FuelPrice(
                fuel=p.fuel, price_per_l=p.price_mad_per_l, effective_from=p.effective_date,
                source=f"Fuel agent, {len(p.sources)} sources (check #{check.id})"[:200], status="pending",
                proposed_by="agent", sources=[src.model_dump() for src in p.sources], check_id=check.id,
            ))
        if proposed:
            _notify_admins(db, "Fuel price to approve", ", ".join(
                f"{p.fuel} {p.price_mad_per_l} MAD/L" for p in proposed) + ". Check the sources in the admin console.")
        if reasons:
            _notify_admins(db, "Fuel check: price kept", check.reason)
        db.commit()
        db.refresh(check)

    monitoring.fuel_checks.labels(check.result).inc()
    log.info("fuel check #%s: %s %s", check.id, check.result, check.reason)
    return check


def start_scheduler():
    """Daily check at fuel_watch_hour, Morocco time. One backend process = one scheduler; with
    several workers, run `python -m app.cli fuel-check` from cron instead."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    s = get_settings()
    scheduler = BackgroundScheduler(timezone=ZoneInfo(s.timezone))
    scheduler.add_job(run_fuel_check, CronTrigger(hour=s.fuel_watch_hour, minute=0, timezone=ZoneInfo(s.timezone)),
                      id="fuel_check", max_instances=1, coalesce=True, misfire_grace_time=3600)
    scheduler.start()
    log.info("fuel check scheduled daily at %02d:00 %s", s.fuel_watch_hour, s.timezone)
    return scheduler
