"""Tests for the secure forgot/reset password flow.

Covers the two public ``/auth`` endpoints, the single-purpose reset JWT, the
account-enumeration guard, and the reset email template.
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import jwt
import pytest

import email_service
from auth import (
    ALGORITHM,
    FORGOT_PASSWORD_MESSAGE,
    PASSWORD_RESET_PURPOSE,
    SECRET_KEY,
    decode_password_reset_token,
)
from conftest import create_user

GENERIC_MESSAGE = FORGOT_PASSWORD_MESSAGE


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _token_from_url(reset_url: str) -> str:
    parsed = urlparse(reset_url)
    assert parsed.path == "/reset-password"
    return parse_qs(parsed.query)["token"][0]


def _capture_reset_email(monkeypatch):
    """Patch the router's email task and return the list of captured calls."""
    calls = []
    monkeypatch.setattr(
        "routers.auth.send_password_reset_email",
        lambda to, name, url: calls.append((to, name, url)),
    )
    return calls


# --------------------------------------------------------------------------- #
# /auth/forgot-password
# --------------------------------------------------------------------------- #
def test_forgot_password_existing_user_is_generic_and_sends(client, db_session, monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://mgj.example")
    calls = _capture_reset_email(monkeypatch)
    user = create_user(db_session, "doctor", email="doc@test.local")

    response = client.post("/auth/forgot-password", json={"email": "doc@test.local"})

    assert response.status_code == 200, response.text
    assert response.json()["message"] == GENERIC_MESSAGE
    assert len(calls) == 1
    to, name, reset_url = calls[0]
    assert to == user.email
    assert name == user.full_name
    assert reset_url.startswith("https://mgj.example/reset-password?token=")

    token = _token_from_url(reset_url)
    claims = decode_password_reset_token(token)
    assert claims["sub"] == str(user.id)
    assert claims["purpose"] == PASSWORD_RESET_PURPOSE


def test_forgot_password_unknown_email_is_identical(client, monkeypatch):
    calls = _capture_reset_email(monkeypatch)

    response = client.post(
        "/auth/forgot-password", json={"email": "nobody@nowhere.local"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["message"] == GENERIC_MESSAGE
    # No email is sent, but the response is indistinguishable from the hit case.
    assert calls == []


def test_forgot_password_token_is_short_lived(client, db_session, monkeypatch):
    calls = _capture_reset_email(monkeypatch)
    create_user(db_session, "nurse", email="nurse@test.local")

    client.post("/auth/forgot-password", json={"email": "nurse@test.local"})
    token = _token_from_url(calls[0][2])
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

    lifetime = payload["exp"] - payload["iat"]
    assert timedelta(minutes=14) < timedelta(seconds=lifetime) <= timedelta(minutes=15)


# --------------------------------------------------------------------------- #
# /auth/reset-password
# --------------------------------------------------------------------------- #
def test_reset_password_rotates_the_hashed_password(client, db_session, monkeypatch):
    calls = _capture_reset_email(monkeypatch)
    user = create_user(db_session, "doctor", email="reset.me@test.local")
    old_hash = user.hashed_password

    client.post("/auth/forgot-password", json={"email": "reset.me@test.local"})
    token = _token_from_url(calls[0][2])

    response = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "brand-new-pass"},
    )
    assert response.status_code == 200, response.text

    db_session.refresh(user)
    assert user.hashed_password != old_hash

    # The new password works; the old one no longer does.
    ok = client.post(
        "/auth/login",
        data={"username": "reset.me@test.local", "password": "brand-new-pass"},
    )
    assert ok.status_code == 200, ok.text
    stale = client.post(
        "/auth/login",
        data={"username": "reset.me@test.local", "password": "password123"},
    )
    assert stale.status_code == 401


def test_reset_password_rejects_short_password(client, db_session, monkeypatch):
    calls = _capture_reset_email(monkeypatch)
    user = create_user(db_session, "doctor", email="short@test.local")
    original = user.hashed_password

    client.post("/auth/forgot-password", json={"email": "short@test.local"})
    token = _token_from_url(calls[0][2])

    response = client.post(
        "/auth/reset-password", json={"token": token, "new_password": "short"}
    )
    assert response.status_code == 400, response.text

    db_session.refresh(user)
    assert user.hashed_password == original


def test_reset_password_rejects_access_token(client, db_session):
    user = create_user(db_session, "doctor", email="access@test.local")
    # A normal login access token must not be usable as a reset token.
    from auth import create_access_token

    access = create_access_token({"sub": str(user.id), "role": user.role})
    original = user.hashed_password

    response = client.post(
        "/auth/reset-password",
        json={"token": access, "new_password": "should-not-work"},
    )
    assert response.status_code == 400, response.text
    db_session.refresh(user)
    assert user.hashed_password == original


def test_reset_token_cannot_be_used_as_bearer_token(client, db_session, monkeypatch):
    calls = _capture_reset_email(monkeypatch)
    create_user(db_session, "doctor", email="reuse@test.local")
    client.post("/auth/forgot-password", json={"email": "reuse@test.local"})
    token = _token_from_url(calls[0][2])

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_reset_password_rejects_expired_token(client, db_session):
    user = create_user(db_session, "doctor", email="expired@test.local")
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "purpose": PASSWORD_RESET_PURPOSE,
            "iat": now - timedelta(minutes=30),
            "exp": now - timedelta(minutes=1),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = client.post(
        "/auth/reset-password",
        json={"token": expired, "new_password": "brand-new-pass"},
    )
    assert response.status_code == 400, response.text


@pytest.mark.parametrize("bad_token", ["", "not-a-jwt", "a.b.c"])
def test_reset_password_rejects_malformed_token(client, bad_token):
    response = client.post(
        "/auth/reset-password",
        json={"token": bad_token, "new_password": "brand-new-pass"},
    )
    assert response.status_code == 400, response.text


# --------------------------------------------------------------------------- #
# Email template
# --------------------------------------------------------------------------- #
def test_password_reset_email_content(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to, subject, html: captured.update(to=to, subject=subject, html=html),
    )

    email_service.send_password_reset_email(
        "ada@example.com", "Ada Lovelace", "https://mgj.example/reset-password?token=abc"
    )

    assert captured["to"] == "ada@example.com"
    assert captured["subject"] == "Reset your MGJ Hospital password"
    assert "Reset Password" in captured["html"]
    assert "https://mgj.example/reset-password?token=abc" in captured["html"]
    assert "15 minutes" in captured["html"]
    assert "Ada" in captured["html"]
    assert email_service.BRAND_TEAL in captured["html"]
