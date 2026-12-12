import json
from decimal import Decimal

from app.pricing import harness, rules
from app.pricing.agent import AgentError, AgentRefused, AgentTimeout
from conftest import FakeAgent

INPUTS = rules.PriceInputs(km=290, minutes=220, seats=4, fuel_type="diesel", l_per_100km=Decimal("4.1"),
                           fuel_mad_per_l=Decimal("15.89"), tolls_mad=Decimal("63"))


def test_formula_matches_the_architecture():
    b = rules.compute(INPUTS)
    # (290 × 4.1 ÷ 100 × 15.89 + 63 + 220 × 0.5) ÷ 4
    assert b["fuel_mad"] == Decimal("188.93")
    assert b["time_mad"] == Decimal("110.00")
    assert b["trip_mad"] == Decimal("361.93")
    assert b["per_seat_mad"] == Decimal("90.48")


def test_invalid_inputs_are_named():
    assert rules.invalid_field(0, 60, 2) == "km"
    assert rules.invalid_field(70, 0, 2) == "minutes"
    assert rules.invalid_field(70, 60, 5) == "seats"
    assert rules.invalid_field(70, 60, 2) is None


def test_segment_price_is_a_distance_share():
    assert rules.segment_price(Decimal("120"), 70, 390) == Decimal("21.54")


def run(agent):
    return harness.explain(agent, INPUTS, rules.compute(INPUTS), timeout=5, max_retries=2)


def reply_with(lines):
    return json.dumps({"status": "ok", "missing": "", "lines": lines})


def test_good_explanation_passes():
    r = run(FakeAgent())
    assert r.status == "ok" and len(r.lines) == 5 and r.checks == {"schema": True, "c5": True}


def test_invented_number_is_blocked_by_c5():
    agent = FakeAgent()
    agent.replies = [reply_with(["Fuel costs 250 MAD.", "Tolls 63 MAD.", "Time 110 MAD.", "Trip 361.93 MAD.", "90.48 MAD each."])]
    r = run(agent)
    assert r.status == "c5_fail" and r.lines is None and agent.calls == 1


def test_off_platform_payment_is_blocked_by_c5():
    agent = FakeAgent()
    agent.replies = [reply_with(["Fuel 188.93 MAD.", "Tolls 63 MAD.", "Time 110 MAD.", "Trip 361.93 MAD.", "Pay 90.48 MAD in cash."])]
    assert run(agent).status == "c5_fail"


def test_timeouts_retry_twice_then_fall_back():
    agent = FakeAgent()
    agent.replies = [AgentTimeout(), AgentTimeout(), AgentTimeout()]
    r = run(agent)
    assert r.status == "timeout" and r.lines is None and r.attempts == 3


def test_schema_failure_is_retried():
    agent = FakeAgent()
    agent.replies = ["not json", reply_with(["only one line"])]
    r = run(agent)
    assert r.status == "ok" and r.attempts == 3


def test_non_retryable_error_stops():
    agent = FakeAgent()
    agent.replies = [AgentError("401", retryable=False)]
    r = run(agent)
    assert r.status == "error" and agent.calls == 1


def test_refusal_falls_back():
    agent = FakeAgent()
    agent.replies = [AgentRefused()]
    assert run(agent).status == "refused"


def test_cannot_know_is_respected():
    agent = FakeAgent()
    agent.replies = [json.dumps({"status": "cannot_know", "lines": [], "missing": "tolls_mad"})]
    r = run(agent)
    assert r.status == "cannot_know" and r.missing == "tolls_mad"


def test_disabled_agent_means_no_explanation():
    assert harness.explain(None, INPUTS, rules.compute(INPUTS), 5, 2).status == "disabled"
