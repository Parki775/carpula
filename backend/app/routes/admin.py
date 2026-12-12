"""Admin: keep car models, fuel prices and tolls current, approve what the fuel agent proposes,
and watch the price flow (C1-C5)."""

from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import trips_logic as tl
from ..models import CarModel, CarProposal, FuelCheck, FuelPrice, PriceLog, TollProposal, TollSegment
from ..pricing.fuel_tolls import latest_fuel_price
from ..security import DB, AdminUser
from .trips import car_view

router = APIRouter(prefix="/admin", tags=["admin"])

Fuel = Literal["diesel", "petrol"]


class FuelIn(BaseModel):
    price_per_l: Decimal = Field(gt=0, le=50)
    fuel: Fuel = "diesel"
    effective_from: date | None = None
    source: str = Field(min_length=3, max_length=200, description="Where the price comes from.")


class TollIn(BaseModel):
    from_place: str
    to_place: str
    highway: bool
    toll_mad: Decimal | None = Field(default=None, ge=0, le=500)
    source: str = Field(min_length=3, max_length=200)


class CarIn(BaseModel):
    make: str = Field(min_length=2, max_length=60)
    model: str = Field(min_length=1, max_length=80)
    fuel_type: Fuel
    l_per_100km: Decimal = Field(ge=2, le=25)
    active: bool = True


# ── Car models ───────────────────────────────────────────────────────────

@router.get("/car-models")
def list_car_models(_: AdminUser, db: DB) -> list[dict]:
    return [car_view(c) for c in db.scalars(select(CarModel).order_by(CarModel.make, CarModel.model))]


def _save_car(db, car: CarModel, body: CarIn) -> dict:
    car.make, car.model, car.fuel_type = body.make.strip(), body.model.strip(), body.fuel_type
    car.l_per_100km, car.active = body.l_per_100km.quantize(Decimal("0.1")), body.active
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That car model already exists.") from e
    return car_view(car)


@router.post("/car-models", status_code=status.HTTP_201_CREATED)
def add_car_model(body: CarIn, _: AdminUser, db: DB) -> dict:
    """Trips posted with this car typed in (and waiting for it) get priced now."""
    from ..agents.car_lookup import attach_car, reprice

    car = CarModel()
    db.add(car)
    out = _save_car(db, car, body)
    ids = attach_car(db, car) if car.active else []
    db.commit()
    reprice(ids)
    return out


@router.put("/car-models/{car_id}")
def edit_car_model(car_id: int, body: CarIn, _: AdminUser, db: DB) -> dict:
    """Trips already posted keep the figures they were priced with."""
    car = db.get(CarModel, car_id)
    if car is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Car model not found.")
    return _save_car(db, car, body)


# ── Car agent: consumption looked up on the web, approved by an admin ──────

class CarLookupIn(BaseModel):
    make: str = Field(min_length=2, max_length=60)
    model: str = Field(min_length=1, max_length=80)


def car_proposal_view(p: CarProposal) -> dict:
    return {"id": p.id, "created_at": p.created_at.isoformat() if p.created_at else None,
            "make": p.make, "model": p.model, "fuel_type": p.fuel_type,
            "l_per_100km": str(p.l_per_100km) if p.l_per_100km is not None else None,
            "sources": p.sources or [], "status": p.status, "reason": p.reason,
            "agent_status": p.agent_status, "agent_latency_ms": p.agent_latency_ms,
            "car_model_id": p.car_model_id}


@router.post("/car-lookups", status_code=status.HTTP_201_CREATED)
def look_up_car(body: CarLookupIn, _: AdminUser) -> dict:
    """Runs the car agent now (can take up to a minute). The result waits for approval."""
    from ..agents.car_lookup import run_car_lookup

    return car_proposal_view(run_car_lookup(body.make, body.model))


@router.get("/car-lookups")
def car_lookups(_: AdminUser, db: DB, limit: int = 20) -> list[dict]:
    rows = db.scalars(select(CarProposal).order_by(CarProposal.id.desc()).limit(min(limit, 100)))
    return [car_proposal_view(p) for p in rows]


def _pending_proposal(db, proposal_id: int) -> CarProposal:
    p = db.get(CarProposal, proposal_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposal not found.")
    if p.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"This proposal is already {p.status}.")
    return p


@router.post("/car-lookups/{proposal_id}/approve")
def approve_car_lookup(proposal_id: int, admin: AdminUser, db: DB) -> dict:
    """Adds the car model, or updates its consumption if that make and model already exist."""
    p = _pending_proposal(db, proposal_id)
    car = db.scalar(select(CarModel).where(CarModel.make == p.make, CarModel.model == p.model))
    if car is None:
        car = CarModel(make=p.make, model=p.model, active=True)
        db.add(car)
    car.fuel_type, car.l_per_100km = p.fuel_type, p.l_per_100km
    db.flush()
    p.status, p.decided_by, p.car_model_id = "approved", admin.id, car.id
    from ..agents.car_lookup import attach_car, reprice

    ids = attach_car(db, car)  # drivers who typed this car in get their price now
    db.commit()
    reprice(ids)
    return car_proposal_view(p)


@router.post("/car-lookups/{proposal_id}/reject")
def reject_car_lookup(proposal_id: int, admin: AdminUser, db: DB) -> dict:
    p = _pending_proposal(db, proposal_id)
    p.status, p.decided_by = "rejected", admin.id
    db.commit()
    return car_proposal_view(p)


# ── Fuel prices ──────────────────────────────────────────────────────────

def fuel_view(f: FuelPrice | None) -> dict | None:
    if f is None:
        return None
    return {"id": f.id, "fuel": f.fuel, "price_per_l": str(f.price_per_l), "effective_from": f.effective_from.isoformat(),
            "source": f.source, "status": f.status, "proposed_by": f.proposed_by, "sources": f.sources,
            "check_id": f.check_id, "created_at": tl.iso_local(f.created_at)}


@router.get("/fuel-price")
def get_fuel_price(_: AdminUser, db: DB) -> dict:
    """The approved price pricing uses now, per fuel (None = not set: those trips get no price)."""
    return {fuel: fuel_view(latest_fuel_price(db, fuel)) for fuel in ("diesel", "petrol")}


@router.post("/fuel-price", status_code=status.HTTP_201_CREATED)
def set_fuel_price(body: FuelIn, admin: AdminUser, db: DB) -> dict:
    """A price typed in by an admin is approved at once."""
    db.add(FuelPrice(fuel=body.fuel, price_per_l=body.price_per_l, effective_from=body.effective_from or date.today(),
                     source=body.source, status="approved", proposed_by="admin", decided_by=admin.id,
                     decided_at=tl.now()))
    db.commit()
    return get_fuel_price(admin, db)


@router.get("/fuel-prices/pending")
def pending_fuel_prices(_: AdminUser, db: DB) -> list[dict]:
    rows = db.scalars(select(FuelPrice).where(FuelPrice.status == "pending").order_by(FuelPrice.id.desc()))
    return [fuel_view(f) for f in rows]


def _decide_fuel(db, price_id: int, admin_id: int, new_status: str) -> dict:
    f = db.get(FuelPrice, price_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fuel price not found.")
    if f.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"This price is already {f.status}.")
    f.status, f.decided_by, f.decided_at = new_status, admin_id, tl.now()
    db.commit()
    return fuel_view(f)


@router.post("/fuel-prices/{price_id}/approve")
def approve_fuel_price(price_id: int, admin: AdminUser, db: DB) -> dict:
    """Only an admin turns a proposal into the price trips use. Trips already priced keep theirs."""
    return _decide_fuel(db, price_id, admin.id, "approved")


@router.post("/fuel-prices/{price_id}/reject")
def reject_fuel_price(price_id: int, admin: AdminUser, db: DB) -> dict:
    return _decide_fuel(db, price_id, admin.id, "rejected")


@router.get("/fuel-checks")
def fuel_checks(_: AdminUser, db: DB, limit: int = 20) -> list[dict]:
    rows = db.scalars(select(FuelCheck).order_by(FuelCheck.id.desc()).limit(min(limit, 200)))
    return [{"id": c.id, "created_at": tl.iso_local(c.created_at), "result": c.result, "reason": c.reason,
             "agent_status": c.agent_status, "agent_attempts": c.agent_attempts,
             "agent_latency_ms": c.agent_latency_ms, "proposal": c.proposal} for c in rows]


@router.post("/fuel-checks", status_code=status.HTTP_202_ACCEPTED)
def run_fuel_check_now(_: AdminUser, background: BackgroundTasks) -> dict:
    """Run the fuel agent now (it can take a minute). Results appear in /admin/fuel-checks."""
    from ..agents.fuel_watch import run_fuel_check

    background.add_task(run_fuel_check)
    return {"started": True}


# ── Tolls ────────────────────────────────────────────────────────────────

@router.get("/tolls")
def list_tolls(_: AdminUser, db: DB) -> list[dict]:
    rows = db.scalars(select(TollSegment).order_by(TollSegment.from_place, TollSegment.to_place))
    return [{"id": t.id, "from_place": t.from_place, "to_place": t.to_place, "highway": t.highway,
             "toll_mad": None if t.toll_mad is None else str(t.toll_mad), "source": t.source} for t in rows]


@router.put("/tolls")
def upsert_toll(body: TollIn, _: AdminUser, db: DB) -> dict:
    if body.highway and body.toll_mad is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A highway leg needs its toll fee.")
    seg = db.scalar(select(TollSegment).where(TollSegment.from_place == body.from_place,
                                              TollSegment.to_place == body.to_place))
    if seg is None:
        seg = TollSegment(from_place=body.from_place, to_place=body.to_place)
        db.add(seg)
    seg.highway, seg.toll_mad, seg.source = body.highway, body.toll_mad, body.source
    db.commit()
    return {"id": seg.id, "from_place": seg.from_place, "to_place": seg.to_place, "highway": seg.highway,
            "toll_mad": None if seg.toll_mad is None else str(seg.toll_mad), "source": seg.source}


# ── Toll agent: ADM tolls looked up on the web, approved by an admin ──────

def toll_proposal_view(p: TollProposal) -> dict:
    return {"id": p.id, "created_at": p.created_at.isoformat() if p.created_at else None,
            "segment_id": p.segment_id, "from_place": p.from_place, "to_place": p.to_place,
            "toll_mad": None if p.toll_mad is None else str(p.toll_mad), "sources": p.sources or [],
            "status": p.status, "reason": p.reason, "agent_status": p.agent_status,
            "agent_latency_ms": p.agent_latency_ms}


@router.post("/toll-checks", status_code=status.HTTP_201_CREATED)
def run_toll_check_now(_: AdminUser) -> list[dict]:
    """Runs the toll agent now for every highway leg (can take up to a minute)."""
    from ..agents.toll_check import run_toll_check

    return [toll_proposal_view(p) for p in run_toll_check()]


@router.get("/toll-proposals")
def toll_proposals(_: AdminUser, db: DB, limit: int = 30) -> list[dict]:
    rows = db.scalars(select(TollProposal).order_by(TollProposal.id.desc()).limit(min(limit, 100)))
    return [toll_proposal_view(p) for p in rows]


def _pending_toll(db, proposal_id: int) -> TollProposal:
    p = db.get(TollProposal, proposal_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposal not found.")
    if p.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"This proposal is already {p.status}.")
    return p


@router.post("/toll-proposals/{proposal_id}/approve")
def approve_toll(proposal_id: int, admin: AdminUser, db: DB) -> dict:
    """Updates the leg's toll; trips still waiting for a price are priced again."""
    from ..agents.toll_check import reprice_waiting

    p = _pending_toll(db, proposal_id)
    seg = db.get(TollSegment, p.segment_id) if p.segment_id else None
    if seg is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That leg is no longer in the toll table.")
    host = (p.sources or [{}])[0].get("url", "")[:120]
    seg.highway, seg.toll_mad = True, p.toll_mad
    seg.source = f"ADM tariff via toll agent, approved ({host})"[:200]
    p.status, p.decided_by = "approved", admin.id
    db.commit()
    reprice_waiting()
    return toll_proposal_view(p)


@router.post("/toll-proposals/{proposal_id}/reject")
def reject_toll(proposal_id: int, admin: AdminUser, db: DB) -> dict:
    p = _pending_toll(db, proposal_id)
    p.status, p.decided_by = "rejected", admin.id
    db.commit()
    return toll_proposal_view(p)


# ── Price flow log and checks ────────────────────────────────────────────

@router.get("/price-log")
def price_log(_: AdminUser, db: DB, limit: int = 50) -> list[dict]:
    rows = db.scalars(select(PriceLog).order_by(PriceLog.id.desc()).limit(min(limit, 500)))
    return [{
        "id": e.id, "trip_id": e.trip_id, "kind": e.kind, "created_at": tl.iso_local(e.created_at),
        "inputs": e.inputs, "breakdown": e.breakdown,
        "price": None if e.price is None else str(e.price), "no_price_field": e.no_price_field,
        "explanation": e.explanation, "verdict_label": e.verdict_label,
        "agent_status": e.agent_status, "agent_attempts": e.agent_attempts,
        "agent_latency_ms": e.agent_latency_ms, "criteria": e.criteria,
    } for e in rows]


@router.get("/criteria")
def criteria_summary(_: AdminUser, db: DB, last: int = 200) -> dict:
    """Pass rate per criterion over the last N agent runs (the dashboard's numbers)."""
    rows = db.scalars(select(PriceLog).order_by(PriceLog.id.desc()).limit(min(last, 5000))).all()
    passed: Counter[str] = Counter()
    total: Counter[str] = Counter()
    agent: Counter[str] = Counter(e.agent_status for e in rows)
    for e in rows:
        for name, ok in (e.criteria or {}).items():
            total[name] += 1
            passed[name] += bool(ok)
    latencies = sorted(e.agent_latency_ms for e in rows if e.agent_latency_ms is not None)
    return {
        "runs": len(rows),
        "criteria": {k: {"pass_rate": round(passed[k] / total[k], 4), "checked": total[k]} for k in sorted(total)},
        "agent_status": dict(agent),
        "agent_latency_ms_p50": latencies[len(latencies) // 2] if latencies else None,
        "agent_latency_ms_p95": latencies[int(len(latencies) * 0.95)] if latencies else None,
    }
