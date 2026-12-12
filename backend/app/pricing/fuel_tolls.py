"""Fuel & toll service: today's approved pump price for the trip's fuel, and the highway tolls
for a route.

Reads only what is stored and approved. It never fills in a missing price (K1).
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..geo import legs
from ..models import FuelPrice, TollSegment


@dataclass
class Quote:
    fuel_mad_per_l: Decimal | None = None
    tolls_mad: Decimal | None = None
    missing: str | None = None  # the field we have no data for


def latest_fuel_price(db: Session, fuel: str = "diesel", status: str = "approved") -> FuelPrice | None:
    return db.scalars(
        select(FuelPrice)
        .where(FuelPrice.fuel == fuel, FuelPrice.status == status)
        .order_by(FuelPrice.effective_from.desc(), FuelPrice.id.desc())
    ).first()


def quote(db: Session, path: list[str], fuel: str) -> Quote:
    price = latest_fuel_price(db, fuel)
    if price is None:
        return Quote(missing=f"gas_price:{fuel}")

    tolls = Decimal(0)
    for a, b in legs(path):
        seg = db.scalars(
            select(TollSegment).where(
                or_(
                    (TollSegment.from_place == a) & (TollSegment.to_place == b),
                    (TollSegment.from_place == b) & (TollSegment.to_place == a),
                )
            )
        ).first()
        if seg is None:
            # We don't know whether this leg is a highway, so we can't price it.
            return Quote(missing=f"toll_table:{a}-{b}")
        if seg.highway:
            if seg.toll_mad is None:
                return Quote(missing=f"toll:{a}-{b}")
            tolls += seg.toll_mad
    return Quote(fuel_mad_per_l=price.price_per_l, tolls_mad=tolls)
