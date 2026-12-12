"""Demo data: realistic students, trips, seat requests and notifications.

    python -m app.cli seed-demo            add the demo data (students, trips, requests)
    python -m app.cli clear-demo           remove everything the demo added

Trips go through the real pricing code (orchestrator.price_trip), and seat requests respect
free seats leg by leg, so the demo behaves exactly like real use.

Every demo account uses DEMO_PASSWORD. Demo accounts are recognised by their email AND that
password, so clear-demo never touches a real account.

Three fixed accounts for live demos, with no trips of their own:
    youssef@aui.ma (driver), salma@aui.ma (rider), admin@aui.ma (admin console)
"""

import random
from datetime import datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, or_, select

from . import db as database
from . import geo
from . import trips_logic as tl
from .config import get_settings
from .models import Booking, CarModel, Notification, PriceLog, Trip, TripStop, User
from .pricing import orchestrator
from .security import hash_password, verify_password

DEMO_PASSWORD = "carpula-demo-2026"
# (name, email, role): the accounts the demo script signs in with.
FIXED = [("Youssef Alami", "youssef@aui.ma", "student"), ("Salma Bennani", "salma@aui.ma", "student"),
         ("Carpula Admin", "admin@aui.ma", "admin")]
SEED = 2026
MAX_STUDENTS = 200

FIRST = [
    "Youssef", "Salma", "Imane", "Anas", "Mehdi", "Hiba", "Omar", "Rania", "Hamza", "Kenza", "Ayoub", "Nada",
    "Ilyas", "Yasmine", "Othmane", "Meryem", "Zakaria", "Aya", "Badr", "Ghita", "Reda", "Lina", "Amine", "Sara",
    "Karim", "Douae", "Soufiane", "Chaimae", "Adam", "Houda", "Achraf", "Wiam", "Ismail", "Nour", "Taha", "Fatima Zahra",
    "Walid", "Oumaima", "Saad", "Khadija", "Nizar", "Asmae", "Mouad", "Malak", "Bilal", "Sanae", "Yassine", "Hajar",
]
LAST = [
    "Alami", "Bennani", "El Idrissi", "Tazi", "Berrada", "Chraibi", "El Fassi", "Benjelloun", "Lahlou", "Sqalli",
    "Ouazzani", "Amrani", "Kettani", "Bouzidi", "El Mansouri", "Naciri", "Hajji", "Benkirane", "Zniber", "Guessous",
    "El Khatib", "Lamrani", "Filali", "Mernissi", "Raji", "Bakkali", "Cherkaoui", "Daoudi", "Squalli", "Benmoussa",
    "Ait Taleb", "Ouali", "Hassani", "Saidi", "Rahmouni", "Belkadi", "Tahiri", "Zerouali", "Kabbaj", "Sebti",
]

# Some trips go city to city on one road, not through Ifrane.
CITY_TO_CITY = [("Casablanca", "Meknes"), ("Rabat", "Meknes"), ("Fez", "Oujda"), ("Taza", "Oujda"),
                ("Marrakech", "Azrou"), ("Tangier", "Meknes"), ("Meknes", "Casablanca"), ("Oujda", "Fez")]

# How often each city is the "other end" of a trip (students travel home mostly to these).
CITY_WEIGHTS = {
    "Fez": 22, "Meknes": 16, "Casablanca": 18, "Rabat": 14, "Marrakech": 6, "Tangier": 5, "Oujda": 4,
    "Agadir": 2, "Beni Mellal": 3, "Khenifra": 2, "Azrou": 3, "Taza": 2, "Khemisset": 1, "Sidi Kacem": 1,
}

PICKUPS = {
    "Fez": ["Place Florence", "Gare de Fès", "Marjane Fès", "Boulevard Allal El Fassi"],
    "Meknes": ["Gare Meknès Amir Abdelkader", "Place El Hedim", "Marjane Meknès"],
    "Casablanca": ["Gare Casa Voyageurs", "Twin Center", "Maarif, Boulevard Zerktouni", "Morocco Mall"],
    "Rabat": ["Gare Rabat Agdal", "Avenue Mohammed V", "Hay Riad, Mahaj Riad"],
    "Ifrane": ["AUI main gate", "AUI Building 39 parking", "Ifrane town centre, Place de la Poste"],
}
NOTES = ["One cabin bag", "Two small bags", "I'll wait by the café", "Can call when I'm there", "", "", "", "Travelling with a friend"]


def _students(rng: random.Random) -> list[tuple[str, str]]:
    """(name, email) pairs. Deterministic, so clear-demo can find them again."""
    out, seen = [], set()
    while len(out) < MAX_STUDENTS:
        first, last = rng.choice(FIRST), rng.choice(LAST)
        local = (first.split()[0][0] + "." + last.replace(" ", "")).lower()
        email = local + "@aui.ma"
        n = 2
        while email in seen:
            email = f"{local}{n}@aui.ma"
            n += 1
        seen.add(email)
        out.append((f"{first} {last}", email))
    return out


def _departure(rng: random.Random, days_from_now: int, to_ifrane: bool) -> datetime:
    """A plausible local departure time: Friday afternoons out of Ifrane, Sunday afternoons back."""
    tz = ZoneInfo(get_settings().timezone)
    day = (datetime.now(tz) + timedelta(days=days_from_now)).date()
    if to_ifrane:
        hour = rng.choice([7, 8, 9, 10, 13, 14, 15, 16, 17])
    else:
        hour = rng.choice([12, 13, 14, 15, 16, 17, 18])
    return datetime.combine(day, time(hour, rng.choice([0, 15, 30, 45])), tz)


def _phone(rng: random.Random) -> str:
    return rng.choice(["06", "07"]) + " " + " ".join(f"{rng.randint(0, 99):02d}" for _ in range(4))


def seed_demo(students: int = 80, trips: int = 60) -> dict:
    rng = random.Random(SEED)
    people = _students(rng)[:students]
    now = datetime.now(timezone.utc)
    pw_hash = hash_password(DEMO_PASSWORD)  # one hash for all demo accounts keeps seeding fast
    counts = {"students": 0, "trips": 0, "bookings": 0, "notifications": 0}

    with database.SessionLocal() as db:
        existing = {e for (e,) in db.execute(select(User.email))}
        for name, email, role in FIXED:
            if email not in existing:
                db.add(User(email=email, name=name, password_hash=pw_hash, role=role, created_at=now - timedelta(days=30)))
                counts["demo_accounts"] = counts.get("demo_accounts", 0) + 1
        users: list[User] = []
        for name, email in people:
            if email in existing:
                continue
            u = User(email=email, name=name, password_hash=pw_hash, created_at=now - timedelta(days=rng.randint(5, 120)))
            db.add(u)
            users.append(u)
        db.commit()
        counts["students"] = len(users)
        if len(users) < 4:
            return counts | {"note": "Demo data is already loaded. Run clear-demo first to start over."}

        drivers = rng.sample(users, k=max(4, len(users) // 3))
        cars = list(db.scalars(select(CarModel).where(CarModel.active)))
        cities = list(CITY_WEIGHTS)
        weights = list(CITY_WEIGHTS.values())
        new_trip_ids: list[int] = []

        for i in range(trips):
            city = rng.choices(cities, weights)[0]
            to_ifrane = rng.random() < 0.5
            origin, destination = (city, geo.IFRANE) if to_ifrane else (geo.IFRANE, city)
            if rng.random() < 0.12:
                origin, destination = rng.choice(CITY_TO_CITY)
            # Most trips are upcoming; about one in eight already happened.
            days = rng.randint(-12, -1) if rng.random() < 0.12 else rng.randint(0, 21)
            departure = _departure(rng, days, to_ifrane)
            if days >= 0 and departure.astimezone(timezone.utc) - now <= tl.CLOSE_BEFORE + timedelta(minutes=30):
                departure += timedelta(days=1)

            path = geo.full_path(origin, destination)
            middle = path[1:-1]
            skip = [p for p in middle if rng.random() < 0.2]
            stops = [p for p in path if p not in skip]
            offsets = geo.offsets(stops)

            if cars and rng.random() < 0.93:
                car = rng.choice(cars)
                car_fields = {"car_model_id": car.id, "car_label": car.label, "fuel_type": car.fuel_type,
                              "l_per_100km": car.l_per_100km}
            else:  # typed in by the driver
                car_fields = {"car_label": "Own car", "fuel_type": rng.choice(["diesel", "petrol"]),
                              "l_per_100km": Decimal(rng.choice(["4.5", "5.2", "6.0", "7.4"]))}
            trip = Trip(
                **car_fields,
                driver_id=rng.choice(drivers).id, origin=origin, destination=destination,
                departure_at=departure.astimezone(timezone.utc), seats_total=rng.choice([2, 3, 3, 4, 4]),
                detour_km=rng.choice([0, 3, 5, 5, 8, 10, 15]), km=offsets[-1][0], minutes=offsets[-1][1],
                status="pricing", created_at=departure.astimezone(timezone.utc) - timedelta(days=rng.randint(1, 6), hours=rng.randint(0, 20)),
                stops=[TripStop(position=k, place=p, km_from_start=o[0], min_from_start=o[1]) for k, (p, o) in enumerate(zip(stops, offsets))],
            )
            db.add(trip)
            db.commit()
            new_trip_ids.append(trip.id)
        counts["trips"] = len(new_trip_ids)

    # Price every trip through the real orchestrator (agent off: no explanation, same price).
    original_factory = orchestrator.agent_factory
    orchestrator.agent_factory = lambda: None
    try:
        for tid in new_trip_ids:
            orchestrator.price_trip(tid)
    finally:
        orchestrator.agent_factory = original_factory

    with database.SessionLocal() as db:
        demo_ids = [u.id for u in db.scalars(select(User).where(User.email.in_([e for _, e in people])))]
        riders = list(db.scalars(select(User).where(User.id.in_(demo_ids))))

        for tid in new_trip_ids:
            trip = db.get(Trip, tid)
            if trip.status != "priced":
                continue
            roll = rng.random()
            if roll < 0.08:
                continue  # left waiting for the driver's tap
            trip.price = _driver_price(rng, trip.suggested_price)
            trip.price_saved_at = trip.created_at + timedelta(minutes=rng.randint(1, 90))
            trip.status = "cancelled" if roll > 0.96 else "open"
            _notify(db, trip.driver_id, "price.ready", "Price ready",
                    f"{trip.origin} → {trip.destination}: {trip.suggested_price} MAD per seat. Tap to save it.",
                    trip.id, None, trip.created_at + timedelta(seconds=5), read=True)
            counts["notifications"] += 1
            if trip.status == "cancelled":
                continue

            stops = [s.place for s in trip.stops]
            for _ in range(rng.randint(0, trip.seats_total + 2)):
                rider = rng.choice(riders)
                if rider.id == trip.driver_id or any(b.rider_id == rider.id for b in trip.bookings):
                    continue
                # Most riders go end to end; some only part of the way.
                if len(stops) > 2 and rng.random() < 0.35:
                    i = rng.randrange(0, len(stops) - 1)
                    j = rng.randrange(i + 1, len(stops))
                else:
                    i, j = 0, len(stops) - 1
                board, alight = stops[i], stops[j]
                seats = 1 if rng.random() < 0.8 else 2
                if tl.free_seats(trip, board, alight) < seats:
                    continue

                departed = tl.utc(trip.departure_at) < now
                status = rng.choices(["accepted", "requested", "rejected", "cancelled"], [60, 25, 10, 5])[0]
                if departed and status == "requested":
                    status = "accepted"
                asked = trip.price_saved_at + timedelta(hours=rng.randint(1, 30))
                place = board if board in PICKUPS else ("Ifrane" if board == geo.IFRANE else None)
                b = Booking(
                    trip_id=trip.id, rider_id=rider.id, board=board, alight=alight, seats=seats, status=status,
                    phone=_phone(rng), pickup=rng.choice(PICKUPS.get(place, [""])) if place else "",
                    note=rng.choice(NOTES), created_at=asked,
                    decided_at=asked + timedelta(hours=rng.randint(1, 12)) if status != "requested" else None,
                )
                trip.bookings.append(b)
                db.flush()
                counts["bookings"] += 1

                _notify(db, trip.driver_id, "seat.requested", "New seat request",
                        f"{rider.name} asks for {seats} seat(s), {board} → {alight}.", trip.id, b.id, asked,
                        read=status != "requested")
                counts["notifications"] += 1
                if status in ("accepted", "rejected"):
                    title, body = (("You're accepted", "{d} accepted your seat, {r}.") if status == "accepted"
                                   else ("Request declined", "{d} declined your request, {r}."))
                    _notify(db, rider.id, "rider." + status, title,
                            body.format(d=trip.driver.name, r=f"{board} → {alight}"), trip.id, b.id, b.decided_at,
                            read=rng.random() < 0.6)
                    counts["notifications"] += 1
        db.commit()
    return counts


def _driver_price(rng: random.Random, fair: Decimal) -> Decimal:
    """Most drivers keep the fair price; some round it up or add a margin, a few ask less."""
    roll = rng.random()
    if roll < 0.55:
        return fair
    if roll < 0.85:
        factor = 1 + Decimal(rng.choice([5, 8, 10, 15, 20, 25, 35])) / 100
    else:
        factor = 1 - Decimal(rng.choice([5, 8, 10])) / 100
    return (fair * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP).quantize(Decimal("0.01"))


def _notify(db, user_id, kind, title, body, trip_id, booking_id, at, read):
    db.add(Notification(user_id=user_id, kind=kind, title=title, body=body, trip_id=trip_id,
                        booking_id=booking_id, created_at=at, read=read))


def clear_demo() -> dict:
    fixed = [e for _, e, _ in FIXED]
    emails = [e for _, e in _students(random.Random(SEED))] + fixed
    with database.SessionLocal() as db:
        candidates = db.scalars(select(User).where(User.email.in_(emails))).all()
        ids = [u.id for u in candidates if verify_password(DEMO_PASSWORD, u.password_hash)]
        if not ids:
            return {"students": 0}
        trip_ids = list(db.scalars(select(Trip.id).where(Trip.driver_id.in_(ids))))
        booking_ids = list(db.scalars(select(Booking.id).where(or_(Booking.rider_id.in_(ids), Booking.trip_id.in_(trip_ids)))))
        db.execute(delete(Notification).where(or_(Notification.user_id.in_(ids), Notification.trip_id.in_(trip_ids),
                                                  Notification.booking_id.in_(booking_ids))))
        db.execute(delete(Booking).where(Booking.id.in_(booking_ids)))
        db.execute(delete(PriceLog).where(PriceLog.trip_id.in_(trip_ids)))
        db.execute(delete(TripStop).where(TripStop.trip_id.in_(trip_ids)))
        db.execute(delete(Trip).where(Trip.id.in_(trip_ids)))
        db.execute(delete(User).where(User.id.in_(ids)))
        db.commit()
    n_fixed = sum(1 for u in candidates if u.id in ids and u.email in fixed)
    return {"students": len(ids) - n_fixed, "demo_accounts": n_fixed, "trips": len(trip_ids),
            "bookings": len(booking_ids)}
