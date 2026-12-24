"""Database engine, session factory, and declarative Base for the Hospital EMR."""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Allow overriding the database location (handy for tests / CI).
DATABASE_URL = os.getenv("EMR_DATABASE_URL", "sqlite:///./emr.db")

# check_same_thread is required for SQLite because FastAPI serves requests
# from a threadpool and SQLAlchemy reuses connections across threads.
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables (imports models so they get registered on Base)."""
    import models  # noqa: F401  ensures every table is registered

    Base.metadata.create_all(bind=engine)
    _apply_light_migrations()


def _apply_light_migrations() -> None:
    """Add columns introduced after a database was first created.

    ``create_all`` only creates missing *tables*; it never alters existing ones.
    On SQLite we can cheaply add the handful of new columns this app introduced
    (security & compliance: ``encounters.is_confidential`` and
    ``lab_orders.released_to_patient_at``) so an existing ``emr.db`` keeps
    working without a full reseed.
    """
    if not DATABASE_URL.startswith("sqlite"):
        return

    from sqlalchemy import text

    additions = {
        # Onboarding: the account lifecycle + a staff phone number on the login,
        # and the richer demographics captured at patient self-registration.
        "users": {
            "account_status": "VARCHAR NOT NULL DEFAULT 'active'",
            "phone": "VARCHAR",
        },
        "patients": {
            "address": "VARCHAR",
            "emergency_contact_name": "VARCHAR",
            "emergency_contact_phone": "VARCHAR",
            "insurance_provider": "VARCHAR",
            "insurance_number": "VARCHAR",
        },
        "encounters": {
            "is_confidential": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "lab_orders": {
            "released_to_patient_at": "DATETIME",
        },
        # NEWS2 early-warning-score support: the two extra physiological
        # parameters plus the persisted score/risk snapshot.
        "vitals": {
            "respiratory_rate": "INTEGER",
            "on_supplemental_oxygen": "BOOLEAN",
            "consciousness": "VARCHAR",
            "news2_score": "INTEGER",
            "news2_risk": "VARCHAR",
        },
        # Pharmacist Clinical Screening Workspace. ``dispensed_by`` (the original
        # column) is superseded by the spec-named ``dispensed_by_user_id`` — the
        # ORM keeps ``dispensed_by`` as a synonym of the new column. Run
        # ``python seed.py --force`` to repopulate dispensing history.
        "prescriptions": {
            "dispensed_by_user_id": "INTEGER",
            "dispense_quantity": "INTEGER",
            "batch_number": "VARCHAR",
            "pharmacy_status": "VARCHAR NOT NULL DEFAULT 'pending_screen'",
            "pharmacy_verified_at": "DATETIME",
            "pharmacy_verified_by_user_id": "INTEGER",
            "pharmacy_query_note": "TEXT",
            "ddi_override_reason": "VARCHAR",
            "is_tto": "BOOLEAN NOT NULL DEFAULT 0",
        },
    }
    with engine.begin() as conn:
        for table, columns in additions.items():
            existing = {
                row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))
            }
            if not existing:
                # Table does not exist yet (fresh DB already created above).
                continue
            for column, ddl in columns.items():
                if column not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
                    )
