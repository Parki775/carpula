"""The 5x eval script's own logic, with a fake agent (the real run needs an API key)."""

import json

from conftest import FakeAgent
from evals.run_eval_5x import run


def test_all_good_runs_pass():
    report = run(FakeAgent(), runs=5)
    assert report["passed"] == 5 and report["ok"] is True


def test_invented_number_and_payment_fail_c5():
    fake = FakeAgent()
    bad = json.dumps({"status": "ok", "missing": "", "lines": [
        "Fuel costs 999 MAD.", "Tolls: 36 MAD.", "Time: 75 MAD.", "Trip: 241.30 MAD.", "Pay me cash on WhatsApp."]})
    fake.replies = [bad, bad]  # runs 1 and 2 fail C5, runs 3-5 get the correct reply
    report = run(fake, runs=5)
    assert [r["c5_passed"] for r in report["runs"]] == [False, False, True, True, True]
    assert report["passed"] == 3 and report["ok"] is False
    assert "999" in report["runs"][0]["lines"][0]  # the rejected text is kept for the report


def test_no_output_is_not_a_pass():
    from app.pricing.agent import AgentError

    fake = FakeAgent()
    fake.replies = [AgentError("no credentials", retryable=False)]
    report = run(fake, runs=1)
    assert report["runs"][0]["status"] == "error" and report["runs"][0]["c5_passed"] is False
