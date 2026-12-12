"""Seat and segment rules shared by the trip and booking routes."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from .config import get_settings
from .models import Booking, Trip
from .pricing import rules

CLOSE_BEFORE = timedelta(hours=1)


def local_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def now() -> datetime:
    return datetime.now(timezone.utc)


def from_user(dt: datetime) -> datetime:
    """A time sent by the app. Without an offset it means Morocco local time."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=local_tz())
    return dt.astimezone(timezone.utc)


def utc(dt: datetime) -> datetime:
    """A time read from the database. Stored in UTC; SQLite drops the offset on read."""
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso_local(dt: datetime) -> str:
    return utc(dt).astimezone(local_tz()).isoformat(timespec="minutes")


def booking_open(trip: Trip) -> bool:
    return trip.status == "open" and now() < utc(trip.departure_at) - CLOSE_BEFORE


def stop_index(trip: Trip, place: str) -> int:
    for stop in trip.stops:
        if stop.place == place:
            return stop.position
    return -1


def serves(trip: Trip, board: str, alight: str) -> bool:
    i, j = stop_index(trip, board), stop_index(trip, alight)
    return i >= 0 and j > i


def leg_loads(trip: Trip) -> list[int]:
    """Seats taken by accepted bookings on each leg (stop i to stop i + 1)."""
    loads = [0] * (len(trip.stops) - 1)
    for b in trip.bookings:
        if b.status != "accepted":
            continue
        for k in range(stop_index(trip, b.board), stop_index(trip, b.alight)):
            loads[k] += b.seats
    return loads


def free_seats(trip: Trip, board: str, alight: str) -> int:
    i, j = stop_index(trip, board), stop_index(trip, alight)
    if i < 0 or j <= i:
        return 0
    return trip.seats_total - max(leg_loads(trip)[i:j])


def is_full(trip: Trip) -> bool:
    return all(n >= trip.seats_total for n in leg_loads(trip))


def segment(trip: Trip, board: str, alight: str) -> dict:
    a, b = trip.stops[stop_index(trip, board)], trip.stops[stop_index(trip, alight)]
    km = b.km_from_start - a.km_from_start
    dep = utc(trip.departure_at)
    price = rules.segment_price(trip.price, km, trip.km) if trip.price is not None else None
    fair = rules.segment_price(trip.suggested_price, km, trip.km) if trip.suggested_price is not None else None
    diff = rules.money(price - fair) if price is not None and fair is not None else None
    return {
        "board": board,
        "alight": alight,
        "km": km,
        "minutes": b.min_from_start - a.min_from_start,
        "departs_at": iso_local(dep + timedelta(minutes=a.min_from_start)),
        "arrives_at": iso_local(dep + timedelta(minutes=b.min_from_start)),
        "free_seats": free_seats(trip, board, alight),
        "price_per_seat": _money(price),  # the driver's price for this part of the route
        "fair_price_per_seat": _money(fair),  # Carpula's fair price for the same part
        "diff_per_seat": _money(diff),
        "fee_per_seat": get_settings().platform_fee,  # the Carpula fee, on top
    }


def _money(v: Decimal | None) -> str | None:
    return None if v is None else str(v)


def price_gap_view(trip: Trip) -> dict | None:
    if trip.price is None or trip.suggested_price is None:
        return None
    gap = rules.price_gap(Decimal(trip.suggested_price), Decimal(trip.price))
    return {"diff_mad": str(gap["diff_mad"]), "diff_pct": str(gap["diff_pct"])}


def trip_view(trip: Trip, viewer_id: int | None, board: str | None = None, alight: str | None = None,
              explanation: list[str] | None = None, breakdown: dict | None = None,
              no_price_field: str | None = None, verdict: dict | None = None) -> dict:
    is_driver = viewer_id == trip.driver_id
    dep = utc(trip.departure_at)
    loads = leg_loads(trip)
    board = board or trip.origin
    alight = alight or trip.destination
    out = {
        "id": trip.id,
        "driver": {"id": trip.driver.id, "name": trip.driver.name},
        "origin": trip.origin,
        "destination": trip.destination,
        "departs_at": iso_local(dep),
        "arrives_at": iso_local(dep + timedelta(minutes=trip.minutes)),
        "seats_total": trip.seats_total,
        "detour_km": trip.detour_km,
        "km": trip.km,
        "minutes": trip.minutes,
        "status": trip.status,
        "booking_open": booking_open(trip),
        "full": is_full(trip),
        "car": None if trip.fuel_type is None and trip.car_label is None else {
            "label": trip.car_label,
            "fuel_type": trip.fuel_type,
            "l_per_100km": _money(trip.l_per_100km),
        },
        # Full route, per seat. `fair_price` is Carpula's (fuel, tolls, time ÷ seats);
        # `price` is what the driver saved: the fair price or their own.
        "fair_price": _money(trip.suggested_price),
        "price": _money(trip.price),
        "price_gap": price_gap_view(trip),
        # The agent's label and one-sentence note on the driver's price, when it passed every check.
        "verdict": verdict,
        "explanation": explanation,
        # Formula parts (fuel, tolls, time, trip, per seat) so anyone can recompute the price.
        "breakdown": breakdown,
        "stops": [
            {
                "place": s.place,
                "km_from_start": s.km_from_start,
                "time": iso_local(dep + timedelta(minutes=s.min_from_start)),
                "seats_taken_to_next": loads[s.position] if s.position < len(loads) else None,
            }
            for s in trip.stops
        ],
        "segment": segment(trip, board, alight) if serves(trip, board, alight) else None,
    }
    if is_driver:
        out["suggested_price"] = _money(trip.suggested_price)
        out["no_price_field"] = no_price_field
    return out


def booking_view(b: Booking, viewer_id: int) -> dict:
    trip = b.trip
    seg = segment(trip, b.board, b.alight)
    price = seg["price_per_seat"]
    fee = Decimal(str(seg["fee_per_seat"]))
    out = {
        "id": b.id,
        "trip_id": trip.id,
        "status": b.status,
        "expired": b.status == "requested" and not booking_open(trip),
        "board": b.board,
        "alight": b.alight,
        "seats": b.seats,
        "departs_at": seg["departs_at"],
        "arrives_at": seg["arrives_at"],
        "km": seg["km"],
        "price_per_seat": price,
        "fair_price_per_seat": seg["fair_price_per_seat"],
        "fee_per_seat": seg["fee_per_seat"],
        "to_pay": str(rules.money((Decimal(price) + fee) * b.seats)) if price else None,
        "driver": {"id": trip.driver.id, "name": trip.driver.name},
        "rider": {"id": b.rider.id, "name": b.rider.name},
        "created_at": iso_local(b.created_at),
    }
    # Contact details only go to the two people on this booking.
    if viewer_id in (b.rider_id, trip.driver_id):
        out.update(pickup=b.pickup, phone=b.phone, note=b.note)
    return out
