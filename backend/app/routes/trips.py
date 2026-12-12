"""Trip service: route, car, time, seats, and the driver's saved price."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Body, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import geo
from .. import trips_logic as tl
from ..events import bus
from ..models import Booking, CarModel, Trip, TripStop
from ..pricing import rules
from ..pricing.orchestrator import latest_log
from ..security import DB, CurrentUser

router = APIRouter(prefix="/trips", tags=["trips"])
cars_router = APIRouter(tags=["trips"])


class TripIn(BaseModel):
    origin: str
    destination: str
    departure_at: datetime = Field(description="ISO time. Without an offset it is Morocco local time.")
    seats: int = Field(ge=1, le=4)
    detour_km: int = Field(default=0, ge=0, le=30)
    skip_stops: list[str] = Field(default_factory=list, description="Places on the way the driver won't stop at.")
    car_model_id: int | None = Field(default=None, description="A car from GET /cars.")
    # A car that isn't listed: its make and model. The car agent looks up its consumption and an
    # admin approves it; until then the trip has no price (never a guess, K1).
    car_make: str | None = Field(default=None, min_length=2, max_length=60)
    car_model: str | None = Field(default=None, min_length=1, max_length=80)
    # Or the driver's own figures, typed in. Missing values mean "no price", never a guess (K1).
    fuel_type: Literal["diesel", "petrol"] | None = None
    l_per_100km: Decimal | None = Field(default=None, gt=0, le=30)


class SavePriceIn(BaseModel):
    price: Decimal | None = Field(default=None, gt=0, le=rules.MAX_DRIVER_PRICE, decimal_places=2,
                                  description="Your own price per seat for the full route. Leave out to keep the fair price.")


def get_trip(db, trip_id: int) -> Trip:
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trip not found.")
    return trip


def own_trip(db, trip_id: int, user_id: int) -> Trip:
    trip = get_trip(db, trip_id)
    if trip.driver_id != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the driver can do this.")
    return trip


def view(db, trip: Trip, user_id: int, board: str | None = None, alight: str | None = None) -> dict:
    entry = latest_log(db, trip.id)
    verdict = latest_log(db, trip.id, "verdict") if trip.price is not None else None
    return tl.trip_view(
        trip, user_id, board, alight,
        explanation=entry.explanation if entry else None,
        breakdown=entry.breakdown if entry else None,
        no_price_field=entry.no_price_field if entry else None,
        verdict=({"label": verdict.verdict_label, "note": verdict.explanation[0]}
                 if verdict and verdict.verdict_label and verdict.explanation else None),
    )


def unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def route_between(origin: str, destination: str) -> list[str]:
    if origin not in geo.ROAD or destination not in geo.ROAD:
        raise unprocessable("Unknown place.")
    try:
        return geo.full_path(origin, destination)
    except geo.NoRoute as e:
        raise unprocessable(str(e)) from e


def car_view(c: CarModel) -> dict:
    return {"id": c.id, "make": c.make, "model": c.model, "label": c.label, "fuel_type": c.fuel_type,
            "l_per_100km": str(c.l_per_100km), "active": c.active}


@cars_router.get("/cars")
def cars(_: CurrentUser, db: DB) -> list[dict]:
    """Car models a driver can pick when posting."""
    rows = db.scalars(select(CarModel).where(CarModel.active).order_by(CarModel.make, CarModel.model))
    return [car_view(c) for c in rows]


@router.get("/places", tags=["trips"])
def places() -> list[str]:
    return geo.PLACES


@router.get("/route")
def route_preview(board: str = Query(alias="from"), alight: str = Query(alias="to")) -> dict:
    """Every place a trip between two places passes, with distance and time from the start.
    Used by the Post screen before the trip exists."""
    path = route_between(board, alight)
    offsets = geo.offsets(path)
    return {
        "stops": [{"place": p, "km_from_start": o[0], "min_from_start": o[1]} for p, o in zip(path, offsets)],
        "km": offsets[-1][0],
        "minutes": offsets[-1][1],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def post_trip(body: TripIn, user: CurrentUser, db: DB, background: BackgroundTasks) -> dict:
    path = route_between(body.origin, body.destination)
    departure = tl.from_user(body.departure_at)
    if departure - tl.now() <= tl.CLOSE_BEFORE:
        raise unprocessable("Departure must be more than 1 hour from now.")

    car_label, fuel_type, l100 = None, body.fuel_type, body.l_per_100km
    car_id, look_up = body.car_model_id, None
    if car_id is None and body.car_make and body.car_model:
        from ..agents.car_lookup import find_listed_car

        listed = find_listed_car(db, body.car_make, body.car_model)
        if listed is not None:
            car_id = listed.id
        else:
            make, model = " ".join(body.car_make.split()), " ".join(body.car_model.split())
            car_label, fuel_type, l100, look_up = f"{make} {model}", None, None, (make, model)
    if car_id is not None:
        car = db.get(CarModel, car_id)
        if car is None or not car.active:
            raise unprocessable("Unknown car model.")
        car_label, fuel_type, l100 = car.label, car.fuel_type, car.l_per_100km
    elif look_up is None and (fuel_type or l100):
        car_label = "Own car"

    stops = [p for p in path if p in (body.origin, body.destination) or p not in body.skip_stops]
    offsets = geo.offsets(stops)
    km, minutes = offsets[-1]

    trip = Trip(
        driver_id=user.id, origin=body.origin, destination=body.destination, departure_at=departure,
        seats_total=body.seats, detour_km=body.detour_km, km=km, minutes=minutes, status="pricing",
        car_model_id=car_id, car_label=car_label, fuel_type=fuel_type,
        l_per_100km=None if l100 is None else Decimal(l100).quantize(Decimal("0.1")),
        stops=[TripStop(position=i, place=p, km_from_start=o[0], min_from_start=o[1])
               for i, (p, o) in enumerate(zip(stops, offsets))],
    )
    db.add(trip)
    db.commit()
    bus.publish("trip.posted", {"trip_id": trip.id, "km": km, "minutes": minutes, "seats": body.seats})
    if look_up:
        from ..agents.car_lookup import lookup_for_driver

        background.add_task(lookup_for_driver, look_up[0], look_up[1], user.id)
    db.refresh(trip)
    return view(db, trip, user.id)


@router.get("")
def search(
    user: CurrentUser, db: DB,
    board: str = Query(alias="from"), alight: str = Query(alias="to"),
) -> list[dict]:
    """Open trips that stop at both places in this order, with a seat free between them."""
    cutoff = tl.now() + tl.CLOSE_BEFORE
    trips = db.scalars(
        select(Trip).where(Trip.status == "open", Trip.departure_at > cutoff).order_by(Trip.departure_at)
    ).all()
    return [
        view(db, t, user.id, board, alight)
        for t in trips
        if t.driver_id != user.id and tl.serves(t, board, alight) and tl.free_seats(t, board, alight) > 0
    ]


@router.get("/mine")
def my_trips(user: CurrentUser, db: DB) -> list[dict]:
    trips = db.scalars(select(Trip).where(Trip.driver_id == user.id).order_by(Trip.departure_at)).all()
    return [view(db, t, user.id) for t in trips]


@router.get("/{trip_id}")
def trip_detail(
    trip_id: int, user: CurrentUser, db: DB,
    board: str | None = Query(default=None, alias="from"), alight: str | None = Query(default=None, alias="to"),
) -> dict:
    trip = get_trip(db, trip_id)
    if trip.status != "open" and trip.driver_id != user.id:
        rider = db.scalar(select(Booking.id).where(Booking.trip_id == trip.id, Booking.rider_id == user.id))
        if rider is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Trip not found.")
    return view(db, trip, user.id, board, alight)


@router.post("/{trip_id}/save-price")
def save_price(trip_id: int, user: CurrentUser, db: DB, body: SavePriceIn | None = Body(default=None)) -> dict:
    """The driver's tap: keep the fair price (no body) or set their own, higher or lower.
    The only way a price is saved, and it is never overwritten afterwards (K3)."""
    trip = own_trip(db, trip_id, user.id)
    if trip.price is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The price is already saved.")
    if trip.status != "priced" or trip.suggested_price is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is no price to save yet.")
    own = body.price if body and body.price is not None else None
    trip.price = rules.money(Decimal(own)) if own is not None else trip.suggested_price
    trip.price_saved_at = tl.now()
    trip.status = "open"
    db.commit()
    bus.publish("price.saved", {"trip_id": trip.id, "price": str(trip.price), "fair_price": str(trip.suggested_price)})
    return view(db, trip, user.id)


@router.post("/{trip_id}/reprice")
def reprice(trip_id: int, user: CurrentUser, db: DB) -> dict:
    """Ask the orchestrator again, e.g. after "No price yet" or once the toll table is fixed."""
    trip = own_trip(db, trip_id, user.id)
    if trip.price is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The price is already saved.")
    if trip.status not in ("priced", "no_price"):
        raise HTTPException(status.HTTP_409_CONFLICT, "The price is still being worked out.")
    trip.status = "pricing"
    db.commit()
    bus.publish("trip.posted", {"trip_id": trip.id, "km": trip.km, "minutes": trip.minutes, "seats": trip.seats_total})
    return view(db, trip, user.id)


@router.post("/{trip_id}/cancel")
def cancel(trip_id: int, user: CurrentUser, db: DB) -> dict:
    trip = own_trip(db, trip_id, user.id)
    if trip.status == "cancelled":
        return view(db, trip, user.id)
    trip.status = "cancelled"
    affected = [b for b in trip.bookings if b.status in ("requested", "accepted")]
    for b in affected:
        b.status = "cancelled"
        b.decided_at = tl.now()
    db.commit()
    bus.publish("trip.cancelled", {"trip_id": trip.id, "booking_ids": [b.id for b in affected]})
    return view(db, trip, user.id)
