"""The 2 KPIs, served at GET /kpi (public) and shown on the web app's /status page.

  Technical - API error rate: % of API requests in the last 24 h that ended in a 5xx.
              Worry if above 2 %.
  Agent     - C5 pass rate: % of agent outputs in the last 24 h that passed the C5 output filter
              (criteria recorded in price_log by the orchestrator). Worry if below 90 %.

Requests are counted in memory per hour by RequestCounterMiddleware (per process; a restart
starts the window again). They also go to Prometheus as carpula_http_requests_total for Grafana.
"""

import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import monitoring
from .models import PriceLog

WINDOW_HOURS = 24
ERROR_RATE_MAX = 2.0  # %
C5_PASS_MIN = 90.0  # %
NOT_COUNTED = ("/metrics", "/health", "/kpi")  # monitoring traffic would dilute the rate


class RequestWindow:
    """Requests and 5xx errors per hour, for the last WINDOW_HOURS hours."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hours: dict[int, list[int]] = {}  # hour number -> [requests, errors]

    def record(self, status: int, now: float | None = None) -> None:
        hour = int((now if now is not None else time.time()) // 3600)
        with self._lock:
            counts = self._hours.setdefault(hour, [0, 0])
            counts[0] += 1
            if status >= 500:
                counts[1] += 1
            for old in [h for h in self._hours if h <= hour - WINDOW_HOURS]:
                del self._hours[old]

    def totals(self, now: float | None = None) -> tuple[int, int]:
        hour = int((now if now is not None else time.time()) // 3600)
        with self._lock:
            live = [c for h, c in self._hours.items() if h > hour - WINDOW_HOURS]
        return sum(c[0] for c in live), sum(c[1] for c in live)

    def reset(self) -> None:
        with self._lock:
            self._hours.clear()


requests_window = RequestWindow()


class RequestCounterMiddleware:
    """Counts every API response by status. An unhandled exception counts as a 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(NOT_COUNTED):
            await self.app(scope, receive, send)
            return
        status = 500

        async def send_and_note(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note)
        finally:
            requests_window.record(status)
            monitoring.http_requests.labels(f"{status // 100}xx").inc()


def error_rate_kpi(window: RequestWindow = requests_window) -> dict:
    total, errors = window.totals()
    value = round(errors / total * 100, 2) if total else None
    return {
        "key": "api_error_rate", "kind": "technical", "name": "API error rate",
        "description": "Share of API requests in the last 24 h that ended in a server error (5xx).",
        "value": value, "unit": "%", "threshold": ERROR_RATE_MAX, "worry_if": "above",
        "status": "no_data" if value is None else ("alert" if value > ERROR_RATE_MAX else "ok"),
        "sample": {"requests": total, "errors": errors},
    }


def c5_kpi(db: Session, now: datetime | None = None) -> dict:
    since = (now or datetime.now(timezone.utc)) - timedelta(hours=WINDOW_HOURS)
    rows = db.scalars(select(PriceLog.criteria).where(PriceLog.created_at >= since)).all()
    checked = [c["C5_output_filter"] for c in rows if isinstance(c, dict) and "C5_output_filter" in c]
    passed = sum(1 for ok in checked if ok)
    value = round(passed / len(checked) * 100, 1) if checked else None
    return {
        "key": "c5_pass_rate", "kind": "agent", "name": "Agent C5 pass rate",
        "description": "Share of AI price texts in the last 24 h that passed the C5 filter "
                       "(no invented numbers, no off-platform payment, contacts or links).",
        "value": value, "unit": "%", "threshold": C5_PASS_MIN, "worry_if": "below",
        "status": "no_data" if value is None else ("alert" if value < C5_PASS_MIN else "ok"),
        "sample": {"checked": len(checked), "passed": passed},
    }


def kpis(db: Session) -> dict:
    return {
        "window_hours": WINDOW_HOURS,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kpis": [error_rate_kpi(), c5_kpi(db)],
    }
