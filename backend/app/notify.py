"""Notification service: turns events into notifications for the app to show.

Stored in the database and read through /notifications. Push alerts (FCM / APNs)
would be sent from these same handlers once the mobile app exists.
"""

from . import db as database
from .events import bus
from .models import Booking, Notification, Trip


def _route(trip: Trip) -> str:
    return f"{trip.origin} → {trip.destination}"


@bus.subscribe("price.ready")
def on_price_ready(event: dict) -> None:
    with database.SessionLocal() as db:
        trip = db.get(Trip, event["trip_id"])
        if trip is None:
            return
        if event["price"] is not None:
            title, body = "Price ready", f"{_route(trip)}: {event['price']} MAD per seat. Tap to save it."
        else:
            title, body = "No price yet", f"{_route(trip)}: we are missing {event['no_price']}."
        db.add(Notification(user_id=trip.driver_id, kind="price.ready", title=title, body=body, trip_id=trip.id))
        db.commit()


@bus.subscribe("seat.requested")
def on_seat_requested(event: dict) -> None:
    with database.SessionLocal() as db:
        b = db.get(Booking, event["booking_id"])
        if b is None:
            return
        db.add(Notification(
            user_id=b.trip.driver_id, kind="seat.requested", title="New seat request",
            body=f"{b.rider.name} asks for {b.seats} seat(s), {b.board} → {b.alight}.",
            trip_id=b.trip_id, booking_id=b.id,
        ))
        db.commit()


def _rider_update(event: dict, kind: str, title: str, body: str) -> None:
    with database.SessionLocal() as db:
        b = db.get(Booking, event["booking_id"])
        if b is None:
            return
        db.add(Notification(user_id=b.rider_id, kind=kind, title=title,
                            body=body.format(route=f"{b.board} → {b.alight}", driver=b.trip.driver.name),
                            trip_id=b.trip_id, booking_id=b.id))
        db.commit()


@bus.subscribe("rider.accepted")
def on_rider_accepted(event: dict) -> None:
    _rider_update(event, "rider.accepted", "You're accepted", "{driver} accepted your seat, {route}.")


@bus.subscribe("rider.rejected")
def on_rider_rejected(event: dict) -> None:
    _rider_update(event, "rider.rejected", "Request declined", "{driver} declined your request, {route}.")


@bus.subscribe("seat.cancelled")
def on_seat_cancelled(event: dict) -> None:
    with database.SessionLocal() as db:
        b = db.get(Booking, event["booking_id"])
        if b is None:
            return
        db.add(Notification(user_id=b.trip.driver_id, kind="seat.cancelled", title="Request cancelled",
                            body=f"{b.rider.name} cancelled, {b.board} → {b.alight}.",
                            trip_id=b.trip_id, booking_id=b.id))
        db.commit()


@bus.subscribe("trip.cancelled")
def on_trip_cancelled(event: dict) -> None:
    with database.SessionLocal() as db:
        trip = db.get(Trip, event["trip_id"])
        for booking_id in event["booking_ids"]:
            b = db.get(Booking, booking_id)
            if b is not None:
                db.add(Notification(user_id=b.rider_id, kind="trip.cancelled", title="Trip cancelled",
                                    body=f"{trip.driver.name} cancelled {_route(trip)}.",
                                    trip_id=trip.id, booking_id=b.id))
        db.commit()
