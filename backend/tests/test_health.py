"""Tests for the unauthenticated ``/health`` readiness probe."""
from database import get_db
from main import app


def test_health_reports_ok(client):
    """A reachable database yields 200 + the connected payload."""
    response = client.get("/health")
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_requires_no_authentication(client):
    """The probe must be callable without a bearer token (Render hits it)."""
    assert client.get("/health").status_code == 200


def test_health_returns_503_when_database_unreachable(client):
    """A broken session (``SELECT 1`` raises) surfaces as 503, not 500."""

    class _BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("database is down")

    def _broken_get_db():
        yield _BrokenSession()

    app.dependency_overrides[get_db] = _broken_get_db
    response = client.get("/health")
    assert response.status_code == 503, response.text
    assert response.json() == {"status": "error", "database": "disconnected"}
