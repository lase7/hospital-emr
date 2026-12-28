"""Database engine, session factory, and declarative Base for the Hospital EMR."""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


def _resolve_database_url() -> str:
    """Resolve the SQLAlchemy database URL from the environment.

    Production (Render) injects ``DATABASE_URL`` pointing at PostgreSQL; local
    development falls back to a SQLite file. ``EMR_DATABASE_URL`` is still
    honoured as a legacy alias so existing developer setups keep working.
    """
    url = (
        os.getenv("DATABASE_URL")
        or os.getenv("EMR_DATABASE_URL")
        or "sqlite:///./hospital.db"
    )
    # Render (and Heroku) hand out ``postgres://`` URLs, but SQLAlchemy 2.x only
    # understands the ``postgresql://`` scheme — normalise it.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


# Allow overriding the database location (handy for tests / CI).
DATABASE_URL = _resolve_database_url()

_IS_SQLITE = DATABASE_URL.startswith("sqlite")
_IS_POSTGRES = DATABASE_URL.startswith("postgresql")

# check_same_thread is required for SQLite because FastAPI serves requests
# from a threadpool and SQLAlchemy reuses connections across threads. For
# PostgreSQL we instead pre-ping and recycle connections so a dropped/stale
# server-side connection (common on managed hosts) is transparently replaced.
if _IS_SQLITE:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
elif _IS_POSTGRES:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=300)
else:
    engine = create_engine(DATABASE_URL)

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
    if not _IS_SQLITE:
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

        # Clinical audit trail: the ``audit_logs`` columns were renamed to their
        # spec names (``actor_id`` / ``resource_type`` / ``resource_id``) with the
        # legacy names kept as ORM synonyms. Rename the physical columns on an
        # already-created SQLite database so it keeps working without a reseed.
        renames = {
            "audit_logs": {
                "actor_user_id": "actor_id",
                "target_type": "resource_type",
                "target_id": "resource_id",
            },
        }
        for table, columns in renames.items():
            existing = {
                row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))
            }
            if not existing:
                continue
            for old, new in columns.items():
                if old in existing and new not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}")
                    )
