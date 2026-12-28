"""Tests for the security-perimeter hardening.

Covers the fail-closed JWT signing key, the clinic-shift token cap, the
single-use password-reset fingerprint, the Render-aware per-IP rate limits, the
security response headers, the production docs/CORS posture, the GET+HEAD
``/health`` probe and the failed-login audit trail.
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from starlette.requests import Request

import audit
import models
from auth import (
    ALGORITHM,
    MAX_ACCESS_TOKEN_EXPIRE_MINUTES,
    SECRET_KEY,
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    password_fingerprint,
    validate_secret_key,
)
from conftest import create_user
from main import build_cors_origins, docs_config, security_headers
from rate_limit import client_ip

DOCTOR = "doctor@hospital.local"
PASSWORD = "password123"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _request(headers=None, client=("203.0.113.7", 51234)):
    raw = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": raw,
            "client": client,
        }
    )


def _capture_reset_email(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "routers.auth.send_password_reset_email",
        lambda to, name, url: calls.append((to, name, url)),
    )
    return calls


def _token_from_url(reset_url):
    return parse_qs(urlparse(reset_url).query)["token"][0]


def _lifetime(token):
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    return exp - datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Fail-closed signing key
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad", [None, "", "short", "secret", "changeme", "dev"])
def test_secret_key_fails_closed_in_production(bad):
    with pytest.raises(RuntimeError):
        validate_secret_key(bad, production=True)


def test_secret_key_rejects_long_placeholder_in_production():
    # >= 32 chars *and* a well-known placeholder must still be refused.
    with pytest.raises(RuntimeError):
        validate_secret_key(
            "dev-secret-change-me-in-production-please-set-SECRET_KEY",
            production=True,
        )


def test_secret_key_accepts_strong_value_in_production():
    strong = "K" * 48
    assert validate_secret_key(strong, production=True) == strong


def test_secret_key_falls_back_in_development():
    assert validate_secret_key(None, production=False)
    assert validate_secret_key("", production=False)
    assert validate_secret_key("anything", production=False) == "anything"


# --------------------------------------------------------------------------- #
# Access-token lifetime is capped at one clinic shift
# --------------------------------------------------------------------------- #
def test_access_token_cannot_exceed_a_clinic_shift():
    token = create_access_token({"sub": "1"}, expires_delta=timedelta(days=30))
    remaining = _lifetime(token)
    assert timedelta(0) < remaining <= timedelta(
        minutes=MAX_ACCESS_TOKEN_EXPIRE_MINUTES + 1
    )


def test_default_access_token_is_within_the_cap():
    token = create_access_token({"sub": "1"})
    assert timedelta(0) < _lifetime(token) <= timedelta(
        minutes=MAX_ACCESS_TOKEN_EXPIRE_MINUTES + 1
    )


def test_login_token_lifetime_is_capped(client, doctor_user):
    response = client.post(
        "/auth/login", data={"username": doctor_user.email, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    assert _lifetime(response.json()["access_token"]) <= timedelta(
        minutes=MAX_ACCESS_TOKEN_EXPIRE_MINUTES + 1
    )


# --------------------------------------------------------------------------- #
# Single-use reset tokens
# --------------------------------------------------------------------------- #
def test_reset_token_carries_password_fingerprint(db_session):
    user = create_user(db_session, "doctor", email="fp@test.local")
    token = create_password_reset_token(user.id, user.hashed_password)
    claims = decode_password_reset_token(token)
    assert claims["pwfp"] == password_fingerprint(user.hashed_password)


def test_reset_token_is_single_use(client, db_session, monkeypatch):
    calls = _capture_reset_email(monkeypatch)
    create_user(db_session, "doctor", email="once@test.local")

    client.post("/auth/forgot-password", json={"email": "once@test.local"})
    token = _token_from_url(calls[0][2])

    first = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "a-strong-new-pass"},
    )
    assert first.status_code == 200, first.text

    replay = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "another-strong-pass"},
    )
    assert replay.status_code == 400, replay.text


# --------------------------------------------------------------------------- #
# Failed-login audit trail
# --------------------------------------------------------------------------- #
def test_failed_login_for_known_user_is_audited(client, db_session):
    create_user(db_session, "doctor", email=DOCTOR)

    response = client.post(
        "/auth/login", data={"username": DOCTOR, "password": "wrong-password"}
    )
    assert response.status_code == 401

    row = (
        db_session.query(models.AuditLog)
        .filter(models.AuditLog.action == audit.LOGIN_FAILED)
        .one()
    )
    assert row.actor_id is not None
    assert "wrong-password" not in str(row.details)
    assert row.details["reason"] == "invalid_credentials"


def test_failed_login_for_unknown_user_is_audited_without_actor(client, db_session):
    response = client.post(
        "/auth/login",
        data={"username": "ghost@nowhere.local", "password": "wrong-password"},
    )
    assert response.status_code == 401

    row = (
        db_session.query(models.AuditLog)
        .filter(models.AuditLog.action == audit.LOGIN_FAILED)
        .one()
    )
    assert row.actor_id is None
    assert "wrong-password" not in str(row.details)


# --------------------------------------------------------------------------- #
# Rate limiting
# --------------------------------------------------------------------------- #
def test_login_is_rate_limited_with_retry_after(client):
    for _ in range(10):
        allowed = client.post(
            "/auth/login",
            data={"username": "ghost@nowhere.local", "password": "nope"},
        )
        assert allowed.status_code == 401, allowed.text

    blocked = client.post(
        "/auth/login", data={"username": "ghost@nowhere.local", "password": "nope"}
    )
    assert blocked.status_code == 429, blocked.text
    assert "Retry-After" in blocked.headers


def test_public_registration_is_rate_limited(client):
    payload = {
        "full_name": "Rate Limited",
        "email": "rl0@test.local",
        "password": "secret123",
        "role": "doctor",
    }
    for index in range(5):
        created = client.post(
            "/auth/register", json={**payload, "email": f"rl{index}@test.local"}
        )
        assert created.status_code == 201, created.text

    blocked = client.post(
        "/auth/register", json={**payload, "email": "rl-final@test.local"}
    )
    assert blocked.status_code == 429, blocked.text


def test_forgot_password_is_rate_limited(client):
    for _ in range(5):
        allowed = client.post(
            "/auth/forgot-password", json={"email": "nobody@nowhere.local"}
        )
        assert allowed.status_code == 200, allowed.text

    blocked = client.post(
        "/auth/forgot-password", json={"email": "nobody@nowhere.local"}
    )
    assert blocked.status_code == 429, blocked.text


def test_health_is_not_rate_limited(client):
    for _ in range(25):
        assert client.get("/health").status_code == 200


# --------------------------------------------------------------------------- #
# Security headers / docs posture / CORS
# --------------------------------------------------------------------------- #
def test_security_headers_present_in_development(client):
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in headers
    # HSTS is production-only (it would break plain-HTTP local dev).
    assert "Strict-Transport-Security" not in headers


def test_security_headers_include_hsts_in_production():
    assert (
        security_headers(True)["Strict-Transport-Security"]
        == "max-age=31536000; includeSubDomains"
    )
    assert "Strict-Transport-Security" not in security_headers(False)


def test_docs_disabled_in_production():
    assert docs_config(True) == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }


def test_docs_enabled_in_development():
    config = docs_config(False)
    assert config["docs_url"] == "/docs"
    assert config["redoc_url"] == "/redoc"
    assert config["openapi_url"] == "/openapi.json"


def test_cors_origins_exclude_localhost_in_production(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://medicore.vercel.app/")
    monkeypatch.setenv(
        "ALLOWED_ORIGINS", "https://app.example.com, https://admin.example.com/"
    )
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    origins = build_cors_origins("production")
    assert origins == [
        "https://medicore.vercel.app",
        "https://app.example.com",
        "https://admin.example.com",
    ]
    assert all("localhost" not in origin for origin in origins)
    assert "*" not in origins


def test_cors_origins_legacy_cors_origins_env_still_works(monkeypatch):
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "https://medicore.vercel.app/")
    origins = build_cors_origins("production")
    assert origins == ["https://medicore.vercel.app"]


def test_cors_origins_include_vite_only_in_development(monkeypatch):
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    origins = build_cors_origins("development")
    assert "http://localhost:5173" in origins
    assert "*" not in origins


# --------------------------------------------------------------------------- #
# Render-aware client-IP key function
# --------------------------------------------------------------------------- #
def test_client_ip_prefers_edge_headers():
    assert client_ip(_request({"CF-Connecting-IP": "9.9.9.9"})) == "9.9.9.9"
    assert client_ip(_request({"True-Client-IP": "8.8.8.8"})) == "8.8.8.8"


def test_client_ip_uses_the_last_forwarded_hop():
    request = _request({"X-Forwarded-For": "1.1.1.1, 2.2.2.2, 3.3.3.3"})
    assert client_ip(request) == "3.3.3.3"


def test_client_ip_falls_back_to_socket_peer():
    assert client_ip(_request()) == "203.0.113.7"


def test_client_ip_defaults_when_no_peer():
    assert client_ip(_request(client=None)) == "127.0.0.1"


# --------------------------------------------------------------------------- #
# /health accepts HEAD (UptimeRobot / Render probes)
# --------------------------------------------------------------------------- #
def test_health_accepts_head(client):
    assert client.head("/health").status_code == 200
