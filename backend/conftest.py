"""Shared pytest fixtures.

Living at the ``backend/`` root means pytest adds this directory to
``sys.path``, so tests can import ``main``, ``models`` etc. directly.
"""
import os
import sys
from datetime import date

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
from rate_limit import limiter  # noqa: E402

DOCTOR_EMAIL = "doctor@hospital.local"
DOCTOR_PASSWORD = "password123"
DEFAULT_PASSWORD = DOCTOR_PASSWORD

ALL_DEMO_ROLES = [
    "super_admin",
    "doctor",
    "nurse",
    "pharmacist",
    "lab_tech",
    "storekeeper",
    "patient",
]

_ROLE_EMAIL = {
    "super_admin": "super_admin@test.local",
    "doctor": "doctor@test.local",
    "nurse": "nurse@test.local",
    "pharmacist": "pharmacist@test.local",
    "lab_tech": "lab_tech@test.local",
    "storekeeper": "storekeeper@test.local",
    "patient": "patient@test.local",
}


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Clear the slowapi in-memory counters before every test.

    The limiter (and its storage) is process-global while ``TestClient`` shares
    one client IP, so without this reset the cumulative login calls of the whole
    suite would trip the per-IP limits and break unrelated tests. Tests that
    specifically exercise throttling still see a clean window.
    """
    limiter.reset()
    yield
    limiter.reset()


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


# --------------------------------------------------------------------------- #
# Role helpers
# --------------------------------------------------------------------------- #
def create_user(db_session, role, email=None, full_name=None, password=DEFAULT_PASSWORD):
    """Create a user with the given role and return the ORM object."""
    email = email or _ROLE_EMAIL.get(role, f"{role}@test.local")
    user = models.User(
        full_name=full_name or role.replace("_", " ").title(),
        email=email,
        hashed_password=hash_password(password),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login_headers(client, email, password=DEFAULT_PASSWORD):
    """Log in and return an ``Authorization`` header dict."""
    response = client.post(
        "/auth/login", data={"username": email, "password": password}
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def header_for(client, db_session):
    """Factory fixture: ``header_for("pharmacist")`` -> auth headers."""

    def _factory(role):
        user = create_user(db_session, role)
        return login_headers(client, user.email)

    return _factory


@pytest.fixture()
def super_admin_headers(client, db_session):
    user = create_user(db_session, "super_admin")
    return login_headers(client, user.email)


@pytest.fixture()
def nurse_headers(client, db_session):
    user = create_user(db_session, "nurse")
    return login_headers(client, user.email)


@pytest.fixture()
def lab_tech_headers(client, db_session):
    user = create_user(db_session, "lab_tech")
    return login_headers(client, user.email)


@pytest.fixture()
def pharmacist_headers(client, db_session):
    user = create_user(db_session, "pharmacist")
    return login_headers(client, user.email)


@pytest.fixture()
def storekeeper_headers(client, db_session):
    user = create_user(db_session, "storekeeper")
    return login_headers(client, user.email)


@pytest.fixture()
def patient_headers(client, db_session):
    user = create_user(db_session, "patient")
    return login_headers(client, user.email)


# --------------------------------------------------------------------------- #
# Clinical fixtures (used across the Phase 1/2 test suite)
# --------------------------------------------------------------------------- #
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


# --------------------------------------------------------------------------- #
# Patient portal fixtures (identity link + cross-patient isolation)
# --------------------------------------------------------------------------- #
def _make_linked_patient(db_session, email, mrn, first, last):
    """Create a role=patient user linked to its own Patient chart."""
    user = create_user(db_session, "patient", email=email)
    patient = models.Patient(
        mrn=mrn,
        first_name=first,
        last_name=last,
        dob=date(1990, 1, 1),
        gender="female",
        phone="+1-555-0100",
        blood_group="O+",
        allergies="None known",
        user_id=user.id,
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    return user, patient


def _seed_patient_chart(db_session, patient, doctor):
    """Attach an encounter (vitals + Rx + completed & pending labs) to a patient."""
    encounter = models.Encounter(
        patient_id=patient.id,
        doctor_id=doctor.id,
        chief_complaint="Check-up",
        diagnosis="Healthy",
        notes="STAFF-ONLY NOTE",
        status="open",
    )
    db_session.add(encounter)
    db_session.commit()
    db_session.refresh(encounter)

    db_session.add(
        models.Vitals(
            encounter_id=encounter.id,
            bp_systolic=120,
            bp_diastolic=80,
            heart_rate=72,
            temp_c=36.6,
            spo2=98,
        )
    )
    db_session.add(
        models.Prescription(
            encounter_id=encounter.id,
            medication_name="Amoxicillin",
            dosage="500 mg",
            frequency="three times daily",
            duration_days=7,
            quantity=21,
        )
    )
    db_session.add(
        models.LabOrder(
            encounter_id=encounter.id,
            patient_id=patient.id,
            test_name="CBC",
            status="completed",
            result_value="5.2 x10^9/L",
            reference_range="4.5-11.0 x10^9/L",
            is_abnormal=False,
        )
    )
    # A pending order that must NOT surface in the portal.
    db_session.add(
        models.LabOrder(
            encounter_id=encounter.id,
            patient_id=patient.id,
            test_name="ECG",
            status="pending",
        )
    )
    db_session.commit()
    return encounter


@pytest.fixture()
def portal_setup(db_session, client):
    """Two linked patients, each with their own chart, plus auth headers."""
    doctor = create_user(db_session, "doctor", email="portal.doctor@test.local")

    user_a, patient_a = _make_linked_patient(
        db_session, "portal.alice@test.local", "MRN-PORTAL-A", "Alice", "Adams"
    )
    user_b, patient_b = _make_linked_patient(
        db_session, "portal.bob@test.local", "MRN-PORTAL-B", "Bob", "Brown"
    )

    encounter_a = _seed_patient_chart(db_session, patient_a, doctor)
    encounter_b = _seed_patient_chart(db_session, patient_b, doctor)

    return {
        "doctor": doctor,
        "patient_a": patient_a,
        "patient_b": patient_b,
        "encounter_a": encounter_a,
        "encounter_b": encounter_b,
        "headers_a": login_headers(client, user_a.email),
        "headers_b": login_headers(client, user_b.email),
    }
