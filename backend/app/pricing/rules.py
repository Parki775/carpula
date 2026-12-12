"""Rules: input validation (C3), the price formula (C1) and the fair-vs-driver price gap.
Pure code, no LLM."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

TIME_MAD_PER_MIN = Decimal("0.5")
MAX_SEATS = 4
CENT = Decimal("0.01")
FUEL_TYPES = ("diesel", "petrol")
# Plausible car consumption, L/100 km. Outside this range is an input error, not a car.
MIN_L_PER_100KM = Decimal("2")
MAX_L_PER_100KM = Decimal("25")
MAX_DRIVER_PRICE = Decimal("2000")


@dataclass(frozen=True)
class PriceInputs:
    km: int
    minutes: int
    seats: int
    fuel_type: str
    l_per_100km: Decimal
    fuel_mad_per_l: Decimal
    tolls_mad: Decimal

    @property
    def litres(self) -> Decimal:
        return Decimal(self.km) * self.l_per_100km / 100


def invalid_field(km: int, minutes: int, seats: int) -> str | None:
    """Name of the first invalid trip input, or None when all are valid."""
    if not isinstance(km, int) or not 0 < km <= 1500:
        return "km"
    if not isinstance(minutes, int) or not 0 < minutes <= 24 * 60:
        return "minutes"
    if not isinstance(seats, int) or not 1 <= seats <= MAX_SEATS:
        return "seats"
    return None


def missing_car_field(fuel_type: str | None, l_per_100km: Decimal | None) -> str | None:
    """Name of the missing or invalid car input. Never filled in with a guess (K1)."""
    if fuel_type is None and l_per_100km is None:
        return "car_model"
    if fuel_type not in FUEL_TYPES:
        return "fuel_type"
    if l_per_100km is None or not MIN_L_PER_100KM <= Decimal(l_per_100km) <= MAX_L_PER_100KM:
        return "l_per_100km"
    return None


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def compute(inputs: PriceInputs) -> dict[str, Decimal]:
    """Per-seat price for the full route:
    (km × L/100km ÷ 100 × fuel price + highway tolls + minutes × 0.5) ÷ seats
    """
    fuel = inputs.litres * inputs.fuel_mad_per_l
    time = Decimal(inputs.minutes) * TIME_MAD_PER_MIN
    total = fuel + inputs.tolls_mad + time
    return {
        "fuel_mad": money(fuel),
        "tolls_mad": money(inputs.tolls_mad),
        "time_mad": money(time),
        "trip_mad": money(total),
        "per_seat_mad": money(total / inputs.seats),
    }


def segment_price(full_route_price: Decimal, segment_km: int, total_km: int) -> Decimal:
    """What a rider on part of the route pays per seat: their share of the distance."""
    return money(full_route_price * Decimal(segment_km) / Decimal(total_km))


# ── Fair price vs the driver's price ─────────────────────────────────────

LABELS = ("below_cost", "fair", "above_cost", "well_above_cost")
FAIR_MAX_PCT = Decimal("10")
ABOVE_MAX_PCT = Decimal("30")


def label_for(diff_pct: Decimal) -> str:
    """The label the numbers allow. The agent picks a label; the harness checks it against this."""
    if diff_pct < 0:
        return "below_cost"
    if diff_pct <= FAIR_MAX_PCT:
        return "fair"
    if diff_pct <= ABOVE_MAX_PCT:
        return "above_cost"
    return "well_above_cost"


def price_gap(fair: Decimal, driver: Decimal) -> dict:
    """Difference between the driver's price and the fair price, per seat."""
    diff = money(driver - fair)
    pct = (diff / fair * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if fair else Decimal(0)
    return {"fair_price_mad": money(fair), "driver_price_mad": money(driver), "diff_mad": diff,
            "diff_pct": pct, "allowed_label": label_for(pct)}
