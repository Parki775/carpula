"""Route data: places, the roads into Ifrane, and distances along them.

Stand-in for OSRM (named in the architecture). Distances and times are approximate.

A trip runs between any two places on one corridor (Ifrane is the end of every corridor),
in either direction: Ifrane -> Rabat, Casablanca -> Meknes, Oujda -> Fez, ...
Places on different corridors (e.g. Casablanca -> Fez) aren't connected yet.
"""

IFRANE = "Ifrane"

# (road km, driving minutes) from each place to Ifrane.
ROAD: dict[str, tuple[int, int]] = {
    IFRANE: (0, 0),
    "Oujda": (390, 300), "Taourirt": (290, 225), "Guercif": (245, 190), "Taza": (180, 140), "Fez": (70, 65),
    "Tangier": (330, 260), "Ksar El Kebir": (215, 170), "Sidi Kacem": (110, 95), "Meknes": (62, 60),
    "Casablanca": (290, 220), "Rabat": (200, 150), "Khemisset": (125, 105),
    "Agadir": (670, 480), "Marrakech": (420, 330), "Beni Mellal": (220, 180), "Khenifra": (90, 80), "Azrou": (17, 20),
    # Far south, on the N1 down to Agadir.
    "Tiznit": (760, 560), "Guelmim": (865, 645), "Tan-Tan": (990, 745), "Laayoune": (1310, 985), "Dakhla": (1830, 1385),
    # Atlantic coast, on the A1/A5 up to Casablanca.
    "El Jadida": (390, 290), "Safi": (535, 385),
    # North-east coast, to the A2 at Taourirt.
    "Berkane": (385, 300), "Saidia": (410, 320),
    # South-east, over the Middle Atlas to Azrou.
    "Midelt": (137, 130), "Errachidia": (277, 260), "Zagora": (567, 530),
}

# Roads into Ifrane, farthest place first.
CORRIDORS: list[list[str]] = [
    ["Oujda", "Taourirt", "Guercif", "Taza", "Fez"],
    ["Saidia", "Berkane", "Taourirt", "Guercif", "Taza", "Fez"],
    ["Tangier", "Ksar El Kebir", "Sidi Kacem", "Meknes"],
    ["Safi", "El Jadida", "Casablanca", "Rabat", "Khemisset", "Meknes"],
    ["Dakhla", "Laayoune", "Tan-Tan", "Guelmim", "Tiznit", "Agadir", "Marrakech", "Beni Mellal", "Khenifra", "Azrou"],
    ["Zagora", "Errachidia", "Midelt", "Azrou"],
]

PLACES: list[str] = [IFRANE, *sorted(p for p in ROAD if p != IFRANE)]


class NoRoute(ValueError):
    pass


def full_path(origin: str, destination: str) -> list[str]:
    """Every place a trip passes through, in driving order, both ends included.
    Raises NoRoute when the two places aren't on one corridor."""
    if origin == destination:
        raise NoRoute("Pick two different places.")
    for corridor in CORRIDORS:
        road = [*corridor, IFRANE]
        if origin in road and destination in road:
            i, j = road.index(origin), road.index(destination)
            return road[i:j + 1] if i < j else list(reversed(road[j:i + 1]))
    raise NoRoute(f"{origin} and {destination} aren't on one road in Carpula yet.")


def connected(origin: str, destination: str) -> bool:
    try:
        full_path(origin, destination)
        return True
    except NoRoute:
        return False


def offsets(stops: list[str]) -> list[tuple[int, int]]:
    """(km, minutes) from the first stop to each stop. Stops lie on one corridor, where the
    distance to Ifrane changes steadily, so the gap is the difference of those distances."""
    start_km, start_min = ROAD[stops[0]]
    return [(abs(start_km - ROAD[p][0]), abs(start_min - ROAD[p][1])) for p in stops]


def legs(path: list[str]) -> list[tuple[str, str]]:
    return list(zip(path, path[1:]))
