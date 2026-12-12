from sqlalchemy import select

from app import db as database
from app import trips_logic as tl
from app.demo import clear_demo, seed_demo
from app.models import Booking, Trip, User
from conftest import signup


def test_demo_data_is_consistent_and_removable(client):
    real = signup(client, "Real Student")
    counts = seed_demo(students=30, trips=20)
    assert counts["students"] == 30 and counts["trips"] == 20 and counts["bookings"] > 0

    with database.SessionLocal() as db:
        trips = db.scalars(select(Trip)).all()
        assert {t.status for t in trips} <= {"open", "priced", "cancelled"}
        for t in trips:
            # Accepted seats never exceed the car on any leg.
            assert all(n <= t.seats_total for n in tl.leg_loads(t))
            assert all(b.rider_id != t.driver_id for b in t.bookings)
            if t.status == "open":
                # The driver saved a price: the fair one or their own, never empty.
                assert t.price is not None and t.suggested_price is not None and t.car_label
        assert db.scalar(select(Booking).where(Booking.status == "accepted")) is not None

    # Running it again doesn't duplicate anyone.
    assert seed_demo(students=30, trips=20)["students"] == 0

    removed = clear_demo()
    assert removed["students"] == 30
    with database.SessionLocal() as db:
        assert [u.email for u in db.scalars(select(User))] == ["real.student@aui.ma"]
        assert db.scalar(select(Trip)) is None
    assert removed["demo_accounts"] == 3
    assert client.get("/auth/me", headers=real).status_code == 200
