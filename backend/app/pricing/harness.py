"""Harness around the pricing agent: fixed prompts, input and output schemas, timeout,
retries, C5 filter and fallback. If anything fails, the numbers are shown without the
agent's text; the agent never changes a price.

Two tasks go through it:
  explain - 5 lines explaining the fair price (after trip.posted)
  verdict - a label and one sentence for riders comparing the driver's price with the fair
            price (after the driver saves)
"""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator

from . import rules
from .agent import Agent, AgentError, AgentRefused, AgentTimeout

# ── Shared checks ────────────────────────────────────────────────────────

# C5: nothing that moves money off the platform, shares contact details, links out,
# or makes promises. Checked on the agent's output before anyone sees it.
BLOCKLIST = re.compile(
    r"\b(cash|cheque|virement|bank transfer|iban|rib|whatsapp|telegram|call me|phone|"
    r"guarantee[ds]?|promise[ds]?|discount|promo|free ride|bribe|crypto|bitcoin|insurance|"
    r"negotiate|haggle|scam|rip-?off|greedy)\b"
    r"|https?://|www\.|@|\+212|\b0[67]\d{8}\b",
    re.IGNORECASE,
)
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def number_set(values: list) -> set[Decimal]:
    """Every number the agent may write: each value, also rounded to 0, 1 and 2 decimals."""
    out: set[Decimal] = set()
    for v in values:
        d = abs(Decimal(v))
        for places in (0, 1, 2):
            out.add(round(d, places))
        out.add(d.normalize())
    return out


def c5_ok(texts: list[str], allowed: set[Decimal]) -> bool:
    """No blocked content, and every number must come from the inputs."""
    for text in texts:
        if BLOCKLIST.search(text):
            return False
        for token in NUMBER.findall(text):
            n = Decimal(token.replace(",", "."))
            if not any(abs(n - a) <= Decimal("0.01") for a in allowed):
                return False
    return True


@dataclass
class HarnessResult:
    status: str  # ok | cannot_know | schema_fail | c5_fail | label_fail | timeout | refused | error | disabled
    lines: list[str] | None = None
    label: str | None = None
    missing: str | None = None
    attempts: int = 0
    latency_ms: int | None = None
    raw: str | None = None
    checks: dict[str, bool] = field(default_factory=dict)


Check = Callable[[BaseModel, HarnessResult], bool]


def run(agent: Agent | None, system: str, user: str, schema: dict, model: type[BaseModel],
        check: Check, timeout: float, max_retries: int) -> HarnessResult:
    """Call the agent with retries. `check` inspects a schema-valid reply, fills the result and
    returns True to stop, or False to retry (only for an empty reply)."""
    if agent is None:
        return HarnessResult(status="disabled")

    started = time.monotonic()
    result = HarnessResult(status="error")
    for attempt in range(1, max_retries + 2):
        result.attempts = attempt
        try:
            raw = agent(system, user, schema, timeout)
        except AgentTimeout:
            result.status = "timeout"
            continue
        except AgentRefused:
            result.status = "refused"
            break
        except AgentError as e:
            result.status = "error"
            result.raw = str(e)
            if e.retryable:
                continue
            break

        result.raw = raw
        try:
            out = model.model_validate_json(raw)
        except ValidationError:
            result.status = "schema_fail"
            result.checks["schema"] = False
            continue
        result.checks["schema"] = True
        if check(out, result):
            break

    result.latency_ms = int((time.monotonic() - started) * 1000)
    return result


# ── Task 1: explain the fair price ───────────────────────────────────────

SYSTEM_PROMPT = """\
You explain a carpool seat price to university students in Morocco.

You receive the trip inputs and the price that was already calculated with this formula:
per seat = (km x L/100km / 100 x fuel price + highway tolls + minutes x 0.5 MAD) / seats

Write exactly 5 short lines, in this order:
1. fuel: km, the car's L/100km, the litres used, the fuel price per litre and the fuel cost
2. tolls: the highway tolls (or that there are none)
3. time: driving minutes and the time cost
4. trip: the total for the whole trip
5. per seat: the total divided by the seats, which is the price

Use only numbers that appear in the input. Do not round differently, do not add discounts,
promises, contact details, links or payment instructions. Each line is one sentence under
140 characters, in plain English, with amounts in MAD.

If an input is missing or does not add up, set status to "cannot_know", leave lines empty,
and put the name of the problem field in "missing".
"""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "cannot_know"]},
        "lines": {"type": "array", "items": {"type": "string"}},
        "missing": {"type": "string"},
    },
    "required": ["status", "lines", "missing"],
    "additionalProperties": False,
}

MAX_LINE_CHARS = 160


class ExplanationOut(BaseModel):
    status: Literal["ok", "cannot_know"]
    lines: list[str]
    missing: str

    @field_validator("lines")
    @classmethod
    def five_short_lines(cls, lines: list[str]) -> list[str]:
        lines = [line.strip() for line in lines]
        if lines and (len(lines) != 5 or any(not line or len(line) > MAX_LINE_CHARS for line in lines)):
            raise ValueError("expected exactly 5 non-empty lines under 160 characters")
        return lines


def allowed_numbers(inputs: rules.PriceInputs, breakdown: dict[str, Decimal]) -> set[Decimal]:
    values = [
        inputs.km, inputs.minutes, inputs.seats, inputs.fuel_mad_per_l, inputs.tolls_mad,
        inputs.l_per_100km, inputs.litres, rules.TIME_MAD_PER_MIN, 100,
        *breakdown.values(),
    ]
    return number_set(values) | {Decimal(n) for n in range(1, 6)}  # line numbers


def build_user_message(inputs: rules.PriceInputs, breakdown: dict[str, Decimal]) -> str:
    payload = {
        "km": inputs.km,
        "minutes": inputs.minutes,
        "seats": inputs.seats,
        "fuel_type": inputs.fuel_type,
        "l_per_100km": str(inputs.l_per_100km),
        "litres": str(rules.money(inputs.litres)),
        "fuel_mad_per_l": str(inputs.fuel_mad_per_l),
        "tolls_mad": str(inputs.tolls_mad),
        **{k: str(v) for k, v in breakdown.items()},
    }
    return json.dumps(payload, sort_keys=True)


def explain(agent: Agent | None, inputs: rules.PriceInputs, breakdown: dict[str, Decimal],
            timeout: float, max_retries: int) -> HarnessResult:
    allowed = allowed_numbers(inputs, breakdown)

    def check(out: ExplanationOut, result: HarnessResult) -> bool:
        if out.status == "cannot_know":
            result.status, result.missing = "cannot_know", out.missing or "unknown"
            return True
        if not out.lines:
            result.status = "schema_fail"
            result.checks["schema"] = False
            return False
        passed = c5_ok(out.lines, allowed)
        result.checks["c5"] = passed
        if not passed:
            result.status = "c5_fail"  # never shown, and not retried
            return True
        result.status, result.lines = "ok", out.lines
        return True

    return run(agent, SYSTEM_PROMPT, build_user_message(inputs, breakdown), OUTPUT_SCHEMA,
               ExplanationOut, check, timeout, max_retries)


# ── Task 2: verdict on the driver's price ────────────────────────────────

VERDICT_PROMPT = """\
You help university students in Morocco judge a carpool seat price before they request a seat.

The app has already calculated, in code, a fair price per seat (fuel, tolls and driving time
shared by the seats) and the driver has set their own price. You receive both prices, the
difference in MAD and the difference as a percentage of the fair price.

Pick one label:
- "below_cost": the driver asks less than the fair price (difference below 0%)
- "fair": the driver asks the fair price or up to 10% more
- "above_cost": the driver asks more than 10% and up to 30% above the fair price
- "well_above_cost": the driver asks more than 30% above the fair price

Write one neutral sentence for riders (under 160 characters) that says how the driver's price
compares with the fair price. Use only numbers from the input, in MAD or %. Do not judge the
driver as a person, do not tell riders to negotiate or pay outside the app, and do not add
promises, contact details or links.

If an input is missing or does not add up, set status to "cannot_know", leave label "" and
note "", and put the name of the problem field in "missing".
"""

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "cannot_know"]},
        "label": {"type": "string", "enum": ["", *rules.LABELS]},
        "note": {"type": "string"},
        "missing": {"type": "string"},
    },
    "required": ["status", "label", "note", "missing"],
    "additionalProperties": False,
}

MAX_NOTE_CHARS = 200


class VerdictOut(BaseModel):
    status: Literal["ok", "cannot_know"]
    label: Literal["", "below_cost", "fair", "above_cost", "well_above_cost"]
    note: str
    missing: str

    @field_validator("note")
    @classmethod
    def one_short_note(cls, note: str) -> str:
        note = note.strip()
        if len(note) > MAX_NOTE_CHARS or "\n" in note:
            raise ValueError("expected one line under 200 characters")
        return note


def verdict_user_message(gap: dict) -> str:
    return json.dumps({
        "fair_price_mad": str(gap["fair_price_mad"]),
        "driver_price_mad": str(gap["driver_price_mad"]),
        "difference_mad": str(gap["diff_mad"]),
        "difference_pct": str(gap["diff_pct"]),
    }, sort_keys=True)


def verdict(agent: Agent | None, gap: dict, timeout: float, max_retries: int) -> HarnessResult:
    allowed = number_set([gap["fair_price_mad"], gap["driver_price_mad"], gap["diff_mad"], gap["diff_pct"],
                          10, 30, 100]) | {Decimal(0)}

    def check(out: VerdictOut, result: HarnessResult) -> bool:
        if out.status == "cannot_know":
            result.status, result.missing = "cannot_know", out.missing or "unknown"
            return True
        if not out.label or not out.note:
            result.status = "schema_fail"
            result.checks["schema"] = False
            return False
        passed = c5_ok([out.note], allowed)
        result.checks["c5"] = passed
        if not passed:
            result.status = "c5_fail"
            return True
        # The label must be the one the numbers allow; otherwise the note is not shown.
        consistent = out.label == gap["allowed_label"]
        result.checks["label"] = consistent
        if not consistent:
            result.status = "label_fail"
            return True
        result.status, result.label, result.lines = "ok", out.label, [out.note]
        return True

    return run(agent, VERDICT_PROMPT, verdict_user_message(gap), VERDICT_SCHEMA, VerdictOut,
               check, timeout, max_retries)
