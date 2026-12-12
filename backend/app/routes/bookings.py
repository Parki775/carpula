"""Booking service: seat requests and the driver's accept or reject."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import trips_logic as tl
from ..events import bus
from ..models import Booking
from ..security import DB, CurrentUser
from .trips import get_trip, own_trip

router = APIRouter(tags=["bookings"])


class BookingIn(BaseModel):
    board: str = Field(description="Stop the rider gets on at.")
    alight: str = Field(description="Stop the rider gets off at.")
    seats: int = Field(default=1, ge=1, le=4)
    phone: str = Field(min_length=6, max_length=40)
    pickup: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=300)


def get_booking(db, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking not found.")
    return booking


def conflict(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


@router.post("/trips/{trip_id}/bookings", status_code=status.HTTP_201_CREATED)
def request_seat(trip_id: int, body: BookingIn, user: CurrentUser, db: DB) -> dict:
    trip = get_trip(db, trip_id)
    if trip.driver_id == user.id:
        raise conflict("You are the driver on this trip.")
    if not tl.booking_open(trip):
        raise conflict("Booking is closed for this trip.")
    if not tl.serves(trip, body.board, body.alight):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "This trip doesn't stop at both places in that order.")
    if tl.free_seats(trip, body.board, body.alight) < body.seats:
        raise conflict("Not enough free seats on that part of the route.")
    active = db.scalar(select(Booking.id).where(
        Booking.trip_id == trip.id, Booking.rider_id == user.id, Booking.status.in_(("requested", "accepted"))
    ))
    if active is not None:
        raise conflict("You already have a request on this trip.")

    booking = Booking(
        trip_id=trip.id, rider_id=user.id, board=body.board, alight=body.alight, seats=body.seats,
        phone=body.phone.strip(), pickup=body.pickup.strip(), note=body.note.strip(),
    )
    db.add(booking)
    db.commit()
    bus.publish("seat.requested", {"booking_id": booking.id, "trip_id": trip.id, "rider_id": user.id})
    db.refresh(booking)
    return tl.booking_view(booking, user.id)


@router.get("/bookings/mine")
def my_bookings(user: CurrentUser, db: DB) -> list[dict]:
    bookings = db.scalars(select(Booking).where(Booking.rider_id == user.id).order_by(Booking.created_at.desc())).all()
    return [tl.booking_view(b, user.id) for b in bookings]


@router.get("/trips/{trip_id}/bookings")
def trip_bookings(trip_id: int, user: CurrentUser, db: DB) -> list[dict]:
    trip = own_trip(db, trip_id, user.id)
    return [tl.booking_view(b, user.id) for b in sorted(trip.bookings, key=lambda b: b.created_at)]


def _decide(booking_id: int, user_id: int, db, accept: bool) -> Booking:
    booking = get_booking(db, booking_id)
    trip = own_trip(db, booking.trip_id, user_id)
    if booking.status != "requested":
        raise conflict(f"This request is already {booking.status}.")
    if not tl.booking_open(trip):
        raise conflict("Booking is closed for this trip.")
    if accept and tl.free_seats(trip, booking.board, booking.alight) < booking.seats:
        raise conflict("Not enough free seats left on that part of the route.")
    booking.status = "accepted" if accept else "rejected"
    booking.decided_at = tl.now()
    db.commit()
    return booking


@router.post("/bookings/{booking_id}/accept")
def accept(booking_id: int, user: CurrentUser, db: DB) -> dict:
    booking = _decide(booking_id, user.id, db, accept=True)
    bus.publish("rider.accepted", {"booking_id": booking.id, "trip_id": booking.trip_id, "rider_id": booking.rider_id})
    return tl.booking_view(booking, user.id)


@router.post("/bookings/{booking_id}/reject")
def reject(booking_id: int, user: CurrentUser, db: DB) -> dict:
    booking = _decide(booking_id, user.id, db, accept=False)
    bus.publish("rider.rejected", {"booking_id": booking.id, "trip_id": booking.trip_id, "rider_id": booking.rider_id})
    return tl.booking_view(booking, user.id)


@router.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: int, user: CurrentUser, db: DB) -> dict:
    booking = get_booking(db, booking_id)
    if booking.rider_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the rider can cancel this request.")
    if booking.status not in ("requested", "accepted"):
        raise conflict(f"This request is already {booking.status}.")
    booking.status = "cancelled"
    booking.decided_at = tl.now()
    db.commit()
    bus.publish("seat.cancelled", {"booking_id": booking.id, "trip_id": booking.trip_id, "rider_id": user.id})
    return tl.booking_view(booking, user.id)
