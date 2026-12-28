"""Deployment-environment helpers shared across the backend.

The single source of truth for "are we running in production?". ``ENV`` defaults
to ``"development"`` so a plain local run (or the test suite) never accidentally
takes a production-only, fail-closed code path.
"""
import os

DEFAULT_ENV = "development"


def current_env() -> str:
    """Return the normalised ``ENV`` value (lower-cased, trimmed)."""
    return (os.getenv("ENV") or DEFAULT_ENV).strip().lower()


def is_production() -> bool:
    """True when the process is running with ``ENV=production``.

    Read lazily so tests can flip the environment with ``monkeypatch`` without
    re-importing a module.
    """
    return current_env() == "production"


# Snapshot taken at import time. The app's security posture (docs exposure,
# CORS origins, HSTS, the signing key) is fixed for the lifetime of the process
# rather than changing under our feet mid-request.
ENV = current_env()
IS_PRODUCTION = ENV == "production"
