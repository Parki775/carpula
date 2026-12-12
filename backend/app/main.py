"""Carpula API (Release 1).

One FastAPI app with a module per service in the architecture:
users (routes/auth), trips, bookings, notifications (notify + routes/notifications),
orchestrator/harness/agent/fuel & tolls (pricing/), the fuel price agent (agents/),
monitoring (/metrics, /admin/criteria).
"""

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from . import kpi, notify  # noqa: F401  (notify registers event handlers)
from .config import check_production, get_settings
from .db import get_db
from .events import bus
from .pricing import orchestrator  # noqa: F401  (registers event handlers)
from .routes import admin, auth, bookings, notifications, trips

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    check_production(s)  # refuses to start with the default JWT secret in production
    bus.inline = s.events_inline
    bus.start()
    scheduler = None
    if s.fuel_watch_enabled:
        from .agents.fuel_watch import start_scheduler

        scheduler = start_scheduler()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)
    bus.stop()


app = FastAPI(title="Carpula API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Counts requests and 5xx errors for the error-rate KPI. Added last = outermost, so it sees every response.
app.add_middleware(kpi.RequestCounterMiddleware)

for module in (auth, trips, bookings, notifications, admin):
    app.include_router(module.router)
app.include_router(trips.cars_router)

app.mount("/metrics", make_asgi_app())


@app.get("/health", tags=["monitoring"])
def health() -> dict:
    return {"ok": True}


@app.get("/kpi", tags=["monitoring"])
def get_kpi(db: Session = Depends(get_db)) -> dict:
    """The 2 KPIs (public): API error rate and the agent's C5 pass rate, last 24 h."""
    return kpi.kpis(db)
