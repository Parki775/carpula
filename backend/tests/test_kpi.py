"""The 2 KPIs: request window, error-rate and C5 numbers, the middleware and GET /kpi."""

from datetime import datetime, timedelta, timezone

from app import db as database
from app import kpi
from app.models import PriceLog
from conftest import signup, tomorrow

HOUR = 3600.0


def test_window_counts_requests_and_5xx():
    w = kpi.RequestWindow()
    for status in (200, 201, 404, 500, 503):
        w.record(status, now=100 * HOUR)
    assert w.totals(now=100 * HOUR) == (5, 2)


def test_window_forgets_requests_older_than_24h():
    w = kpi.RequestWindow()
    w.record(500, now=100 * HOUR)
    w.record(200, now=120 * HOUR)
    assert w.totals(now=123 * HOUR) == (2, 1)  # 23 h later: still inside
    assert w.totals(now=124 * HOUR + 1) == (1, 0)  # 24 h later: the old hour is gone


def test_error_rate_alerts_above_2_percent():
    w = kpi.RequestWindow()
    for i in range(100):
        w.record(500 if i < 3 else 200)
    k = kpi.error_rate_kpi(w)
    assert k["value"] == 3.0 and k["status"] == "alert" and k["sample"] == {"requests": 100, "errors": 3}


def test_error_rate_ok_at_2_percent_and_no_data_when_empty():
    w = kpi.RequestWindow()
    for i in range(50):
        w.record(500 if i == 0 else 200)
    assert kpi.error_rate_kpi(w)["status"] == "ok"  # exactly 2 % is not "above 2 %"
    assert kpi.error_rate_kpi(kpi.RequestWindow())["status"] == "no_data"


def _log(db, trip_id: int, c5: bool | None, age_hours: float = 1) -> None:
    criteria = {"C1_price_correct": True} | ({} if c5 is None else {"C5_output_filter": c5})
    db.add(PriceLog(trip_id=trip_id, inputs={}, agent_status="ok", criteria=criteria,
                    created_at=datetime.now(timezone.utc) - timedelta(hours=age_hours)))


def _a_trip(client) -> int:
    driver = signup(client, "Kpi Driver")
    return client.post("/trips", headers=driver, json={"origin": "Ifrane", "destination": "Fez", "seats": 2,
                                                       "departure_at": tomorrow()}).json()["id"]


def test_c5_rate_from_price_log_last_24h(client):
    trip = _a_trip(client)
    with database.SessionLocal() as db:
        db.query(PriceLog).delete()
        for ok in (True,) * 8 + (False,) * 2:
            _log(db, trip, ok)
        _log(db, trip, False, age_hours=30)  # outside the window
        _log(db, trip, None)  # no agent text: not counted
        db.commit()
        k = kpi.c5_kpi(db)
    assert k["value"] == 80.0 and k["status"] == "alert" and k["sample"] == {"checked": 10, "passed": 8}


def test_kpi_endpoint_is_public_and_counts_errors(client):
    kpi.requests_window.reset()
    client.get("/trips/999999")  # an ordinary API call (401 without a token): counted, not an error
    body = client.get("/kpi").json()  # monitoring calls themselves are not counted
    keys = [k["key"] for k in body["kpis"]]
    assert keys == ["api_error_rate", "c5_pass_rate"] and body["window_hours"] == 24
    assert body["kpis"][0]["sample"] == {"requests": 1, "errors": 0}


def test_middleware_counts_a_crash_as_500():
    import asyncio

    async def crashing_app(scope, receive, send):
        raise RuntimeError("boom")

    kpi.requests_window.reset()
    mw = kpi.RequestCounterMiddleware(crashing_app)
    try:
        asyncio.run(mw({"type": "http", "path": "/trips"}, None, None))
    except RuntimeError:
        pass
    assert kpi.requests_window.totals() == (1, 1)
