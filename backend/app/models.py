from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="student")  # student | admin
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Trip(Base):
    """A drive posted by a driver.

    status:
      pricing   - posted; the orchestrator is working on the price
      priced    - a price was computed; waiting for the driver's tap to save it
      no_price  - the orchestrator could not price it (see the latest price log)
      open      - the driver saved the price; riders can request seats
      cancelled - the driver cancelled
    Booking also closes 1 hour before departure; that is computed, not stored.
    """

    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    origin: Mapped[str] = mapped_column(String(80))
    destination: Mapped[str] = mapped_column(String(80))
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    seats_total: Mapped[int] = mapped_column(Integer)
    detour_km: Mapped[int] = mapped_column(Integer, default=0)
    # The car, copied onto the trip when it is posted (so editing a model later never changes
    # the inputs of a trip already priced). Missing values mean "no price" (K1).
    car_model_id: Mapped[int | None] = mapped_column(ForeignKey("car_models.id"))
    car_label: Mapped[str | None] = mapped_column(String(120))
    fuel_type: Mapped[str | None] = mapped_column(String(10))  # diesel | petrol
    l_per_100km: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    km: Mapped[int] = mapped_column(Integer)
    minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pricing", index=True)

    # Full-route price per seat. `suggested_price` is the orchestrator's fair price; `price` is
    # what the driver saves (the fair price, or their own) and is never overwritten (K3).
    suggested_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    price_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    driver: Mapped[User] = relationship()
    stops: Mapped[list["TripStop"]] = relationship(order_by="TripStop.position", cascade="all, delete-orphan")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="trip")


class TripStop(Base):
    """Cities the trip stops at, in driving order, with distance and time from the start."""

    __tablename__ = "trip_stops"
    __table_args__ = (UniqueConstraint("trip_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    place: Mapped[str] = mapped_column(String(80))
    km_from_start: Mapped[int] = mapped_column(Integer)
    min_from_start: Mapped[int] = mapped_column(Integer)


class Booking(Base):
    """A rider's seat request for part of a trip.

    status: requested | accepted | rejected | cancelled. Only accepted bookings take seats.
    """

    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id"), index=True)
    rider_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    board: Mapped[str] = mapped_column(String(80))
    alight: Mapped[str] = mapped_column(String(80))
    seats: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="requested", index=True)
    pickup: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    trip: Mapped[Trip] = relationship(back_populates="bookings")
    rider: Mapped[User] = relationship()


class CarModel(Base):
    """A car a driver can pick when posting. Consumption is the maker's combined L/100 km."""

    __tablename__ = "car_models"
    __table_args__ = (UniqueConstraint("make", "model"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    make: Mapped[str] = mapped_column(String(60))
    model: Mapped[str] = mapped_column(String(80))
    fuel_type: Mapped[str] = mapped_column(String(10))  # diesel | petrol
    l_per_100km: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def label(self) -> str:
        return f"{self.make} {self.model}"


class PriceLog(Base):
    """One row per agent run on a trip, with what went in, what came out and the checks.

    kind:
      price   - the price flow after trip.posted (formula + 5-line explanation)
      verdict - after the driver saves a price: fair vs driver price, label and rider note
    """

    __tablename__ = "price_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="price", index=True)
    verdict_label: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    inputs: Mapped[dict] = mapped_column(JSON)
    breakdown: Mapped[dict | None] = mapped_column(JSON)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    no_price_field: Mapped[str | None] = mapped_column(String(120))
    explanation: Mapped[list | None] = mapped_column(JSON)
    agent_status: Mapped[str] = mapped_column(String(30))
    agent_attempts: Mapped[int] = mapped_column(Integer, default=0)
    agent_latency_ms: Mapped[int | None] = mapped_column(Integer)
    agent_raw: Mapped[str | None] = mapped_column(Text)
    criteria: Mapped[dict] = mapped_column(JSON, default=dict)


class FuelPrice(Base):
    """Pump price per litre. Pricing uses only `approved` rows.

    status: approved | pending | rejected. The fuel agent can only add `pending` rows;
    an admin approves them (K1). A price an admin types in is approved at once.
    """

    __tablename__ = "fuel_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    fuel: Mapped[str] = mapped_column(String(20), default="diesel")
    price_per_l: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    effective_from: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(10), default="approved", index=True)
    proposed_by: Mapped[str] = mapped_column(String(10), default="admin")  # admin | agent | seed
    sources: Mapped[list | None] = mapped_column(JSON)  # [{url, quote}] for agent proposals
    check_id: Mapped[int | None] = mapped_column(ForeignKey("fuel_checks.id"))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FuelCheck(Base):
    """One run of the fuel price agent: what it proposed, and whether the code checks passed."""

    __tablename__ = "fuel_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    result: Mapped[str] = mapped_column(String(20))  # proposed | rejected | cannot_know | timeout | error | ...
    reason: Mapped[str] = mapped_column(String(500), default="")
    proposal: Mapped[dict | None] = mapped_column(JSON)
    agent_status: Mapped[str] = mapped_column(String(30), default="")
    agent_attempts: Mapped[int] = mapped_column(Integer, default=0)
    agent_latency_ms: Mapped[int | None] = mapped_column(Integer)
    agent_raw: Mapped[str | None] = mapped_column(Text)


class CarProposal(Base):
    """A car's consumption looked up by the car agent. Waits for an admin: approving it adds (or
    updates) the car model; pricing only ever reads car_models.

    status: pending | approved | rejected   (rejected also covers lookups that failed the checks)
    """

    __tablename__ = "car_proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    make: Mapped[str] = mapped_column(String(60))
    model: Mapped[str] = mapped_column(String(80))
    fuel_type: Mapped[str | None] = mapped_column(String(10))
    l_per_100km: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    sources: Mapped[list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    reason: Mapped[str] = mapped_column(String(500), default="")
    agent_status: Mapped[str] = mapped_column(String(30), default="")
    agent_latency_ms: Mapped[int | None] = mapped_column(Integer)
    agent_raw: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    car_model_id: Mapped[int | None] = mapped_column(ForeignKey("car_models.id"))


class TollSegment(Base):
    """One leg between two neighbouring places. `highway` legs must have a toll fee (K1)."""

    __tablename__ = "toll_segments"
    __table_args__ = (UniqueConstraint("from_place", "to_place"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    from_place: Mapped[str] = mapped_column(String(80))
    to_place: Mapped[str] = mapped_column(String(80))
    highway: Mapped[bool] = mapped_column(Boolean, default=False)
    toll_mad: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    source: Mapped[str] = mapped_column(String(200), default="")


class TollProposal(Base):
    """A highway leg's toll looked up by the toll agent. Waits for an admin: approving it updates
    the toll table; pricing only ever reads toll_segments.

    status: pending | approved | rejected   (rejected also covers figures that failed the checks)
    """

    __tablename__ = "toll_proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    segment_id: Mapped[int | None] = mapped_column(ForeignKey("toll_segments.id"))
    from_place: Mapped[str] = mapped_column(String(80))
    to_place: Mapped[str] = mapped_column(String(80))
    toll_mad: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    sources: Mapped[list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    reason: Mapped[str] = mapped_column(String(500), default="")
    agent_status: Mapped[str] = mapped_column(String(30), default="")
    agent_latency_ms: Mapped[int | None] = mapped_column(Integer)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(500), default="")
    trip_id: Mapped[int | None] = mapped_column(ForeignKey("trips.id"))
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("bookings.id"))
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
