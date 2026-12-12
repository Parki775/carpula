"""Starter data: car models, fuel prices and the toll table.

Fuel: Casablanca pump prices on 1 Dec 2026, as checked by the team. Tolls: Rabat -> Meknes on
the A2 is 36 MAD (ADM), split evenly over our two legs. Every other highway toll is a
PLACEHOLDER: replace it with the ADM toll table in the admin console before trusting a price.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .geo import CORRIDORS, IFRANE
from .models import CarModel, FuelPrice, TollSegment

PLACEHOLDER = "placeholder - replace with the ADM toll table"
A2_SOURCE = "ADM A2 Rabat-Meknes 36 MAD, split 18 + 18 over our two legs"

# (make, model, fuel, L/100 km combined)
CAR_MODELS: list[tuple[str, str, str, str]] = [
    ("Dacia", "Logan 1.5 dCi 95", "diesel", "4.1"),
    ("Dacia", "Logan 1.0 TCe 100", "petrol", "5.5"),
    ("Hyundai", "Tucson 1.6 T-GDI 177", "petrol", "6.9"),
]

# (fuel, MAD per litre, effective from, source)
FUEL_PRICES: list[tuple[str, str, date, str]] = [
    ("diesel", "15.89", date(2026, 12, 1), "Casablanca pump price, 1 Dec 2026 (team check)"),
    ("petrol", "14.29", date(2026, 12, 1), "Casablanca pump price, 1 Dec 2026 (team check)"),
]

# (from, to, highway, toll MAD, source). Legs listed in driving order towards Ifrane.
TOLL_LEGS: list[tuple[str, str, bool, str | None, str]] = [
    ("Oujda", "Taourirt", True, "25", PLACEHOLDER), ("Taourirt", "Guercif", True, "15", PLACEHOLDER),
    ("Guercif", "Taza", True, "20", PLACEHOLDER), ("Taza", "Fez", True, "30", PLACEHOLDER),
    ("Fez", IFRANE, False, None, ""),
    ("Tangier", "Ksar El Kebir", True, "25", PLACEHOLDER), ("Ksar El Kebir", "Sidi Kacem", False, None, ""),
    ("Sidi Kacem", "Meknes", False, None, ""), ("Meknes", IFRANE, False, None, ""),
    ("Casablanca", "Rabat", True, "23", PLACEHOLDER),
    ("Rabat", "Khemisset", True, "18", A2_SOURCE), ("Khemisset", "Meknes", True, "18", A2_SOURCE),
    ("Agadir", "Marrakech", True, "80", PLACEHOLDER), ("Marrakech", "Beni Mellal", False, None, ""),
    ("Beni Mellal", "Khenifra", False, None, ""), ("Khenifra", "Azrou", False, None, ""), ("Azrou", IFRANE, False, None, ""),
    ("Dakhla", "Laayoune", False, None, ""), ("Laayoune", "Tan-Tan", False, None, ""), ("Tan-Tan", "Guelmim", False, None, ""),
    ("Guelmim", "Tiznit", False, None, ""), ("Tiznit", "Agadir", False, None, ""),
    ("Safi", "El Jadida", True, "35", PLACEHOLDER), ("El Jadida", "Casablanca", True, "25", PLACEHOLDER),
    ("Saidia", "Berkane", False, None, ""), ("Berkane", "Taourirt", False, None, ""),
    ("Zagora", "Errachidia", False, None, ""), ("Errachidia", "Midelt", False, None, ""), ("Midelt", "Azrou", False, None, ""),
]


def seed(db: Session) -> None:
    """Adds whatever is missing. Never changes rows that are already there."""
    cars = {(c.make, c.model) for c in db.scalars(select(CarModel))}
    for make, model, fuel, l100 in CAR_MODELS:
        if (make, model) not in cars:
            db.add(CarModel(make=make, model=model, fuel_type=fuel, l_per_100km=Decimal(l100)))

    fuels = {f for (f,) in db.execute(select(FuelPrice.fuel))}
    for fuel, price, effective, source in FUEL_PRICES:
        if fuel not in fuels:
            db.add(FuelPrice(fuel=fuel, price_per_l=Decimal(price), effective_from=effective, source=source,
                             status="approved", proposed_by="seed"))

    existing = {(t.from_place, t.to_place) for t in db.scalars(select(TollSegment))}
    for a, b, highway, toll, source in TOLL_LEGS:
        if (a, b) not in existing:
            db.add(TollSegment(from_place=a, to_place=b, highway=highway,
                               toll_mad=Decimal(toll) if toll else None,
                               source=source if highway else "national road, no toll"))
    db.commit()


def _check_legs_cover_corridors() -> None:
    legs = {(a, b) for a, b, *_ in TOLL_LEGS}
    for corridor in CORRIDORS:
        path = [*corridor, IFRANE]
        for leg in zip(path, path[1:]):
            assert leg in legs, f"missing toll leg {leg}"


_check_legs_cover_corridors()
