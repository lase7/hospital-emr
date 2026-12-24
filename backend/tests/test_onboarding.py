"""Tests for the self-service onboarding router (``/onboarding``).

Covers staff self-registration + the admin verification queue, and patient
self-registration (auto-approved, auto-MRN, linked portal chart).
"""
import models
from auth import create_access_token

STAFF_PAYLOAD = {
    "full_name": "Dr. Ada Lovelace",
    "email": "ada.lovelace@hospital.local",
    "password": "secret123",
    "role": "doctor",
    "employee_id": "EMP-9001",
    "department": "Cardiology",
    "license_number": "MD-9001",
    "specialty": "Interventional Cardiology",
    "assigned_ward": "Ward B",
    "phone": "+1-202-555-0301",
    "bio": "New consultant.",
}

PATIENT_PAYLOAD = {
    "full_name": "New Patient",
    "email": "new.patient@hospital.local",
    "password": "secret123",
    "first_name": "New",
    "last_name": "Patient",
    "dob": "1995-06-15",
    "gender": "female",
    "phone": "+1-202-555-0400",
    "blood_group": "A-",
    "allergies": "None known",
    "address": "1 Demo Street",
    "emergency_contact_name": "Next Of Kin",
    "emergency_contact_phone": "+1-202-555-0401",
    "insurance_provider": "Acme Health",
    "insurance_number": "ACME-0001",
}


def _staff(**overrides):
    payload = dict(STAFF_PAYLOAD)
    payload.update(overrides)
    return payload


def _patient(**overrides):
    payload = dict(PATIENT_PAYLOAD)
    payload.update(overrides)
    return payload


def _signup_staff(client, **overrides):
    response = client.post("/onboarding/staff", json=_staff(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# Staff self-registration
# --------------------------------------------------------------------------- #
def test_staff_signup_creates_pending_account(client):
    body = _signup_staff(client)
    assert body["role"] == "doctor"
    assert body["account_status"] == "pending_approval"
    assert body["is_active"] is True
    profile = body["staff_profile"]
    assert profile["employee_id"] == "EMP-9001"
    assert profile["department"] == "Cardiology"
    assert profile["verified_at"] is None
    assert profile["verified_by_user_id"] is None


def test_staff_signup_duplicate_email(client):
    _signup_staff(client)
    response = client.post(
        "/onboarding/staff", json=_staff(employee_id="EMP-9002")
    )
    assert response.status_code == 409


def test_staff_signup_duplicate_employee_id(client):
    _signup_staff(client)
    response = client.post(
        "/onboarding/staff", json=_staff(email="other.doctor@hospital.local")
    )
    assert response.status_code == 409


def test_staff_signup_rejects_privileged_role(client):
    response = client.post("/onboarding/staff", json=_staff(role="super_admin"))
    assert response.status_code == 422


def test_staff_signup_rejects_short_password(client):
    response = client.post("/onboarding/staff", json=_staff(password="short"))
    assert response.status_code == 422


def test_pending_staff_cannot_login(client):
    _signup_staff(client)
    response = client.post(
        "/auth/login",
        data={
            "username": STAFF_PAYLOAD["email"],
            "password": STAFF_PAYLOAD["password"],
        },
    )
    assert response.status_code == 403
    assert "approval" in response.json()["detail"].lower()


def test_pending_staff_token_is_refused(client, db_session):
    _signup_staff(client)
    user = (
        db_session.query(models.User)
        .filter(models.User.email == STAFF_PAYLOAD["email"])
        .first()
    )
    token = create_access_token({"sub": str(user.id), "role": user.role})
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 403


# --------------------------------------------------------------------------- #
# Patient self-registration
# --------------------------------------------------------------------------- #
def test_patient_signup_creates_linked_chart(client, db_session):
    response = client.post("/onboarding/patient", json=_patient())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "patient"
    assert body["account_status"] == "active"
    assert body["mrn"].startswith("MRN-")
    assert body["patient_id"]

    patient = db_session.get(models.Patient, body["patient_id"])
    assert patient is not None
    assert patient.address == "1 Demo Street"
    assert patient.insurance_provider == "Acme Health"
    assert patient.user_id == body["user_id"]


def test_patient_signup_duplicate_email(client):
    client.post("/onboarding/patient", json=_patient())
    response = client.post("/onboarding/patient", json=_patient(first_name="Copy"))
    assert response.status_code == 409


def test_patient_signup_can_log_in_and_browse_portal(client):
    client.post("/onboarding/patient", json=_patient())

    login = client.post(
        "/auth/login",
        data={"username": PATIENT_PAYLOAD["email"], "password": "secret123"},
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "patient"

    profile = client.get("/portal/profile", headers=headers)
    assert profile.status_code == 200, profile.text
    assert profile.json()["last_name"] == "Patient"


def test_patient_signup_allocates_sequential_mrn(client, db_session):
    first = client.post(
        "/onboarding/patient",
        json=_patient(email="p1@hospital.local", first_name="One"),
    ).json()
    second = client.post(
        "/onboarding/patient",
        json=_patient(email="p2@hospital.local", first_name="Two"),
    ).json()
    first_num = int(first["mrn"].split("-")[1])
    second_num = int(second["mrn"].split("-")[1])
    assert second_num == first_num + 1


# --------------------------------------------------------------------------- #
# Admin verification queue
# --------------------------------------------------------------------------- #
def test_admin_lists_pending_requests(client, super_admin_headers):
    _signup_staff(client)
    response = client.get("/onboarding/requests", headers=super_admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["pending_count"] == 1
    request = body["requests"][0]
    assert request["email"] == STAFF_PAYLOAD["email"]
    assert request["account_status"] == "pending_approval"
    assert request["staff_profile"]["employee_id"] == "EMP-9001"


def test_status_filter_excludes_pending(client, super_admin_headers):
    _signup_staff(client)
    response = client.get(
        "/onboarding/requests", params={"status": "active"}, headers=super_admin_headers
    )
    assert response.status_code == 200
    assert response.json()["requests"] == []
    assert response.json()["pending_count"] == 1


def test_non_admin_cannot_view_requests(client, auth_headers):
    assert client.get("/onboarding/requests", headers=auth_headers).status_code == 403


def test_approve_activates_account(client, super_admin_headers, db_session):
    created = _signup_staff(client)

    response = client.post(
        f"/onboarding/requests/{created['user_id']}/approve",
        json={"note": "Credentials verified"},
        headers=super_admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["account_status"] == "active"
    profile = body["staff_profile"]
    assert profile["verified_at"] is not None
    assert profile["verified_by_name"] == "Super Admin"

    # The applicant can now sign in.
    login = client.post(
        "/auth/login",
        data={
            "username": STAFF_PAYLOAD["email"],
            "password": STAFF_PAYLOAD["password"],
        },
    )
    assert login.status_code == 200, login.text


def test_reject_suspends_account(client, super_admin_headers):
    created = _signup_staff(client)
    response = client.post(
        f"/onboarding/requests/{created['user_id']}/reject",
        headers=super_admin_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["account_status"] == "suspended"
    assert response.json()["is_active"] is False

    login = client.post(
        "/auth/login",
        data={
            "username": STAFF_PAYLOAD["email"],
            "password": STAFF_PAYLOAD["password"],
        },
    )
    assert login.status_code == 403


def test_approve_unknown_application_is_404(client, super_admin_headers):
    response = client.post(
        "/onboarding/requests/999999/approve", headers=super_admin_headers
    )
    assert response.status_code == 404


def test_approve_patient_account_is_rejected(client, super_admin_headers):
    patient = client.post("/onboarding/patient", json=_patient()).json()
    response = client.post(
        f"/onboarding/requests/{patient['user_id']}/approve", headers=super_admin_headers
    )
    assert response.status_code == 400


# --------------------------------------------------------------------------- #
# Self status
# --------------------------------------------------------------------------- #
def test_my_status_for_approved_staff(client, super_admin_headers):
    created = _signup_staff(client)
    client.post(
        f"/onboarding/requests/{created['user_id']}/approve", headers=super_admin_headers
    )

    login = client.post(
        "/auth/login",
        data={
            "username": STAFF_PAYLOAD["email"],
            "password": STAFF_PAYLOAD["password"],
        },
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = client.get("/onboarding/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["account_status"] == "active"
    assert me.json()["staff_profile"]["employee_id"] == "EMP-9001"
