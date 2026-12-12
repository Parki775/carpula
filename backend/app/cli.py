"""Setup commands.

    python -m app.cli create-db                create the PostgreSQL database named in .env (if missing)
    python -m app.cli init-db                  create the tables and load the starter cars/fuel/tolls
    python -m app.cli reset-db --yes           DELETE every table and start again (then run seed-demo)
    python -m app.cli create-admin EMAIL NAME  create an admin account (asks for the password)
    python -m app.cli make-admin EMAIL         make an account that signed up in the app an admin
    python -m app.cli seed-demo [STUDENTS] [TRIPS]   add demo students, trips and requests (default 80, 60)
    python -m app.cli seed-demo --if-empty     the same, only when the demo accounts aren't there yet
                                               (used on start when CARPULA_SEED_DEMO=true)
    python -m app.cli clear-demo               remove all demo data (real accounts are untouched)
    python -m app.cli ai-check                 one real Claude call per pricing task: status, time, text
    python -m app.cli fuel-check               run the fuel price agent once (proposals wait for approval)
    python -m app.cli car-lookup MAKE MODEL    look up a car's consumption (the proposal waits for approval)
    python -m app.cli toll-check               look up the ADM tolls of the highway legs (proposals wait)
"""

import getpass
import sys

from sqlalchemy import select

from . import db as database
from .models import User
from .security import hash_password
from .seed import seed


def create_db() -> None:
    """Connects to the server's built-in "postgres" database and creates ours if it's missing."""
    import psycopg
    from sqlalchemy.engine import make_url

    from .config import get_settings

    url = make_url(get_settings().database_url)
    if url.get_backend_name() != "postgresql":
        sys.exit("CARPULA_DATABASE_URL isn't a PostgreSQL address; nothing to create.")
    try:
        with psycopg.connect(host=url.host, port=url.port or 5432, user=url.username, password=url.password,
                             dbname="postgres", autocommit=True) as conn:
            if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (url.database,)).fetchone():
                print(f"Database {url.database} already exists.")
            else:
                conn.execute(f'CREATE DATABASE "{url.database}"')
                print(f"Created database {url.database}.")
    except psycopg.OperationalError as e:
        first = str(e).splitlines()[0]
        hint = " Check the password in backend/.env." if "password authentication failed" in first else " Is PostgreSQL running?"
        sys.exit(f"Couldn't connect to PostgreSQL: {first}.{hint}")


def init_db() -> None:
    database.create_tables()
    with database.SessionLocal() as db:
        seed(db)
    print("Tables created and starter data loaded.")


def reset_db() -> None:
    from .db import Base
    from . import models  # noqa: F401  (registers the tables)

    Base.metadata.drop_all(database.engine)
    init_db()
    print("All tables were emptied and created again. Load demo data with: python -m app.cli seed-demo")


def ai_check() -> None:
    """Calls Claude for real (needs ANTHROPIC_API_KEY or `ant auth login`), even when
    CARPULA_AI_ENABLED is false, with the Ifrane -> Rabat demo trip."""
    from decimal import Decimal

    from .config import get_settings
    from .pricing import harness, rules
    from .pricing.agent import ClaudeAgent

    s = get_settings()
    inputs = rules.PriceInputs(km=200, minutes=150, seats=3, fuel_type="diesel", l_per_100km=Decimal("4.1"),
                               fuel_mad_per_l=Decimal("15.89"), tolls_mad=Decimal("36"))
    breakdown = rules.compute(inputs)
    print(f"Model {s.ai_model}, timeout {s.ai_timeout_seconds}s, {s.ai_max_retries} retries.")
    print("Trip: Ifrane -> Rabat, 200 km, 150 min, 3 seats, Logan dCi 4.1 L/100km, diesel 15.89, tolls 36")
    print("Fair price (code):", {k: str(v) for k, v in breakdown.items()})
    agent = ClaudeAgent()

    r = harness.explain(agent, inputs, breakdown, s.ai_timeout_seconds, s.ai_max_retries)
    print()
    print(f"[explain] status={r.status} latency={r.latency_ms} ms attempts={r.attempts} checks={r.checks}")
    for line in r.lines or []:
        print("  " + line)
    if r.status != "ok":
        print("  raw:", (r.raw or "")[:500])

    gap = rules.price_gap(breakdown["per_seat_mad"], Decimal("90"))
    v = harness.verdict(agent, gap, s.ai_timeout_seconds, s.ai_max_retries)
    print()
    print(f"[verdict] driver price 90.00: status={v.status} latency={v.latency_ms} ms attempts={v.attempts} "
          f"checks={v.checks}")
    print(f"  label={v.label} (code allows {gap['allowed_label']})")
    for line in v.lines or []:
        print("  " + line)
    if v.status != "ok":
        print("  raw:", (v.raw or "")[:500])
    if r.status == "timeout" or v.status == "timeout":
        print()
        print("Timed out: raise CARPULA_AI_TIMEOUT_SECONDS in .env, or try CARPULA_AI_MODEL=claude-haiku-5-5.")


def car_lookup(make: str, model: str) -> None:
    from .agents.car_lookup import run_car_lookup

    print(f"Looking up {make} {model} on the web (can take a minute)...")
    p = run_car_lookup(make, model)
    print(f"Proposal #{p.id}: {p.status} (agent {p.agent_status}, {p.agent_latency_ms} ms)")
    if p.l_per_100km is not None:
        print(f"  {p.fuel_type}, {p.l_per_100km} L/100 km, {len(p.sources or [])} source(s)")
    for src in p.sources or []:
        print(f"  - {src['url']}: {src['quote'][:120]}")
    if p.reason:
        print("Note:", p.reason)


def toll_check() -> None:
    from .agents.toll_check import run_toll_check

    print("Looking up the ADM highway tolls on the web (can take a minute)...")
    for p in run_toll_check():
        line = f"  {p.from_place} -> {p.to_place}: {p.toll_mad} MAD, {p.status}" if p.from_place != "-" else f"  {p.status}"
        print(line + (f" ({p.reason})" if p.reason else ""))
        for src in p.sources or []:
            print(f"      {src['url']}: {src['quote'][:100]}")
    print("Approve or reject proposals in the admin console (Highway tolls).")


def fuel_check() -> None:
    from .agents.fuel_watch import make_fuel_agent, run_fuel_check

    print("Searching the web for Morocco's pump prices (can take a minute)...")
    c = run_fuel_check(make_fuel_agent())
    print(f"Check #{c.id}: {c.result} (agent {c.agent_status}, {c.agent_latency_ms} ms, {c.agent_attempts} attempt(s))")
    if c.reason:
        print("Reason:", c.reason)
    for p in (c.proposal or {}).get("prices", []):
        print(f"  {p['fuel']}: {p['price_mad_per_l']} MAD/L from {p['effective_date']}, {len(p['sources'])} source(s)")
    print("Approve or reject proposals in the admin console (Fuel prices to approve).")


def create_admin(email: str, name: str) -> None:
    password = getpass.getpass("Password (8+ characters): ")
    if len(password) < 8:
        sys.exit("Password too short.")
    with database.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            user = User(email=email.lower(), name=name, password_hash=hash_password(password))
            db.add(user)
        user.role = "admin"
        db.commit()
    print(f"{email} is an admin.")


def make_admin(email: str) -> None:
    with database.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            sys.exit(f"No account for {email}. Sign up in the app first.")
        user.role = "admin"
        db.commit()
    print(f"{email} is an admin.")


def main(argv: list[str]) -> None:
    import logging
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    if argv[:1] == ["create-db"]:
        create_db()
    elif argv[:1] == ["init-db"]:
        init_db()
    elif argv[:1] == ["reset-db"]:
        if argv[1:] != ["--yes"]:
            sys.exit("This deletes every trip, account and price. Run `python -m app.cli reset-db --yes` to go ahead.")
        reset_db()
    elif argv[:1] == ["ai-check"]:
        ai_check()
    elif argv[:1] == ["fuel-check"]:
        fuel_check()
    elif argv[:1] == ["toll-check"]:
        toll_check()
    elif argv[:1] == ["car-lookup"] and len(argv) >= 3:
        car_lookup(argv[1], " ".join(argv[2:]))
    elif argv[:1] == ["make-admin"] and len(argv) == 2:
        make_admin(argv[1])
    elif argv[:1] == ["create-admin"] and len(argv) == 3:
        create_admin(argv[1], argv[2])
    elif argv == ["seed-demo", "--if-empty"]:
        from sqlalchemy import select

        from . import db as database
        from .demo import FIXED, seed_demo
        from .models import User

        with database.SessionLocal() as db:
            present = db.scalar(select(User.id).where(User.email == FIXED[0][1])) is not None
        print("Demo data already present." if present else f"Added: {seed_demo()}")
    elif argv[:1] == ["seed-demo"] and len(argv) <= 3:
        from .demo import DEMO_PASSWORD, seed_demo

        result = seed_demo(*(int(a) for a in argv[1:]))
        print("Added:", result)
        print(f"Every demo account signs in with the password in app/demo.py (DEMO_PASSWORD = {DEMO_PASSWORD!r}).")
    elif argv[:1] == ["clear-demo"]:
        from .demo import clear_demo

        print("Removed:", clear_demo())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
