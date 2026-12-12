"""Live eval: the REAL pricing agent (Claude), 5 runs of one fixed case, criterion C5.

    cd backend
    python evals/run_eval_5x.py            # needs ANTHROPIC_API_KEY (or an `ant auth login` profile)

Case: Ifrane -> Rabat, 200 km, 150 min, 3 seats, diesel 4.1 L/100 km at 15.89 MAD/L,
36 MAD tolls -> 80.43 MAD per seat.

Each run sends the price explanation task through the production harness
(app/pricing/harness.explain: fixed prompt, JSON schema, timeout, retries, C5 filter) and checks
C5: every number in the text comes from the inputs, and nothing moves payment off the platform,
shares contact details or links out. A run with no text to check (timeout, error, refusal,
wrong shape) counts as not passed.

Prints each run and "C5: X/5 passed", writes evals/results.json, and exits 1 if fewer than 4/5
pass (2 if the agent can't be reached at all, e.g. no API key).
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import get_settings  # noqa: E402
from app.pricing import harness, rules  # noqa: E402
from app.pricing.agent import Agent  # noqa: E402

RUNS = 5
PASS_MIN = 4
EXPECTED_PER_SEAT = Decimal("80.43")
CASE = rules.PriceInputs(km=200, minutes=150, seats=3, fuel_type="diesel", l_per_100km=Decimal("4.1"),
                         fuel_mad_per_l=Decimal("15.89"), tolls_mad=Decimal("36"))
RESULTS = Path(__file__).resolve().parent / "results.json"


def lines_of(result: harness.HarnessResult) -> list[str]:
    """The agent's lines: the accepted ones, or for a C5 failure the rejected ones from the raw reply."""
    if result.lines:
        return result.lines
    try:
        return [str(line) for line in json.loads(result.raw or "")["lines"]]
    except (ValueError, KeyError, TypeError):
        return []


def run(agent: Agent, runs: int = RUNS, timeout: float = 30.0, max_retries: int = 2) -> dict:
    breakdown = rules.compute(CASE)
    if breakdown["per_seat_mad"] != EXPECTED_PER_SEAT:  # the formula itself must be right first (C1)
        raise SystemExit(f"Formula gives {breakdown['per_seat_mad']}, expected {EXPECTED_PER_SEAT}")
    allowed = harness.allowed_numbers(CASE, breakdown)

    out = []
    for i in range(1, runs + 1):
        result = harness.explain(agent, CASE, breakdown, timeout, max_retries)
        text = lines_of(result)
        # C5 on what the agent wrote. No text (timeout, error, ...) is not a pass.
        c5 = bool(text) and result.status in ("ok", "c5_fail") and harness.c5_ok(text, allowed)
        out.append({"run": i, "status": result.status, "c5_passed": c5, "attempts": result.attempts,
                    "latency_ms": result.latency_ms, "lines": text,
                    "error": result.raw if not text and result.raw else None})
        snippet = " | ".join(text)[:160] or (result.raw or "")[:160] or "(no output)"
        print(f"Run {i}: {'PASS' if c5 else 'FAIL'}  status={result.status}  attempts={result.attempts}  "
              f"latency={result.latency_ms} ms\n    {snippet}")

    passed = sum(r["c5_passed"] for r in out)
    return {
        "eval": "C5 output filter, real agent, 5 runs",
        "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": get_settings().ai_model,
        "case": {"route": "Ifrane -> Rabat", "km": CASE.km, "minutes": CASE.minutes, "seats": CASE.seats,
                 "fuel": CASE.fuel_type, "l_per_100km": str(CASE.l_per_100km),
                 "fuel_mad_per_l": str(CASE.fuel_mad_per_l), "tolls_mad": str(CASE.tolls_mad),
                 "expected_per_seat_mad": str(EXPECTED_PER_SEAT)},
        "runs": out,
        "passed": passed,
        "total": runs,
        "threshold": PASS_MIN,
        "ok": passed >= PASS_MIN,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds per agent call (default 30)")
    args = parser.parse_args()

    from app.pricing.agent import make_agent

    print(f"C5 eval: {RUNS} runs, Ifrane -> Rabat, expected {EXPECTED_PER_SEAT} MAD/seat, "
          f"provider {get_settings().ai_provider}, model "
          f"{get_settings().gemini_model if get_settings().ai_provider == 'gemini' else get_settings().ai_model}\n")
    agent = make_agent()
    report = run(agent, timeout=args.timeout, max_retries=get_settings().ai_max_retries)
    RESULTS.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    summary = f"C5: {report['passed']}/{report['total']} passed"
    print(f"\n{summary}  (need {PASS_MIN}/{RUNS})  ->  {RESULTS.relative_to(BACKEND)}")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"## {summary}\n\n| Run | C5 | Status | Output |\n|---|---|---|---|\n")
            for r in report["runs"]:
                snippet = (" ".join(r["lines"]) or r["error"] or "").replace("|", "/")[:120]
                f.write(f"| {r['run']} | {'pass' if r['c5_passed'] else 'FAIL'} | {r['status']} | {snippet} |\n")

    if all(r["status"] == "error" for r in report["runs"]):
        print("The agent could not be reached (no API key or credentials?).", file=sys.stderr)
        return 2
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
