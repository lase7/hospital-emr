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
