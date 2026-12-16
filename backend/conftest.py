"""Shared pytest fixtures.

Living at the ``backend/`` root means pytest adds this directory to
``sys.path``, so tests can import ``main``, ``models`` etc. directly.
"""
import os
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(__file__))

import models  # noqa: E402
from auth import hash_password  # noqa: E402
from database import Base, get_db  # noqa: E402
from main import app  # noqa: E402

DOCTOR_EMAIL = "doctor@hospital.local"
DOCTOR_PASSWORD = "password123"


@pytest.fixture()
def db_session():
    """A fresh in-memory SQLite database per test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    """FastAPI TestClient wired to the per-test database."""

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def doctor_user(db_session):
    user = models.User(
        full_name="Dr. Test Stone",
        email=DOCTOR_EMAIL,
        hashed_password=hash_password(DOCTOR_PASSWORD),
        role="doctor",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def auth_headers(client, doctor_user):
    response = client.post(
        "/auth/login",
        data={"username": doctor_user.email, "password": DOCTOR_PASSWORD},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def patient(client, auth_headers):
    """A created patient, returned as its JSON dict."""
    payload = {
        "mrn": "MRN-TEST-001",
        "first_name": "John",
        "last_name": "Doe",
        "dob": "1980-05-14",
        "gender": "male",
        "phone": "+1-555-0000",
        "blood_group": "O+",
        "allergies": "None known",
    }
    response = client.post("/patients/", json=payload, headers=auth_headers)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def encounter(client, auth_headers, patient):
    """An encounter opened for the default patient."""
    payload = {
        "patient_id": patient["id"],
        "chief_complaint": "Fever",
        "diagnosis": "Viral infection",
        "notes": "Rest and fluids.",
        "status": "open",
    }
    response = client.post("/encounters/", json=payload, headers=auth_headers)
    assert response.status_code == 201, response.text
    return response.json()
