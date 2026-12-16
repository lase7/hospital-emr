"""Tests for the /auth router."""
from conftest import DOCTOR_PASSWORD

NEW_USER = {
    "full_name": "New Doctor",
    "email": "new.doc@hospital.local",
    "password": "secret123",
    "role": "doctor",
}


def test_register_creates_user_without_leaking_password(client):
    response = client.post("/auth/register", json=NEW_USER)
    assert response.status_code == 201, response.text

    body = response.json()
    assert body["email"] == NEW_USER["email"]
    assert body["role"] == "doctor"
    assert body["full_name"] == NEW_USER["full_name"]
    assert "password" not in body
    assert "hashed_password" not in body


def test_register_duplicate_email_conflicts(client):
    assert client.post("/auth/register", json=NEW_USER).status_code == 201
    response = client.post("/auth/register", json=NEW_USER)
    assert response.status_code == 409


def test_register_rejects_short_password(client):
    response = client.post(
        "/auth/register", json={**NEW_USER, "password": "short"}
    )
    assert response.status_code == 422


def test_login_success_returns_bearer_token(client, doctor_user):
    response = client.post(
        "/auth/login",
        data={"username": doctor_user.email, "password": DOCTOR_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_login_wrong_password_is_unauthorized(client, doctor_user):
    response = client.post(
        "/auth/login",
        data={"username": doctor_user.email, "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_login_unknown_user_is_unauthorized(client):
    response = client.post(
        "/auth/login",
        data={"username": "nobody@hospital.local", "password": "password123"},
    )
    assert response.status_code == 401


def test_me_requires_authentication(client):
    assert client.get("/auth/me").status_code == 401


def test_me_returns_current_user(client, auth_headers, doctor_user):
    response = client.get("/auth/me", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == doctor_user.id
    assert body["email"] == doctor_user.email


def test_me_rejects_invalid_token(client):
    response = client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401

