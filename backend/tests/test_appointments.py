"""Tests for appointments: patient booking/cancel + staff read view.

Covers auth gates, the role gate, booking validation, cross-patient isolation
(list + cancel), cancel state rules, and the staff listing endpoint.
"""
from datetime import datetime

import pytest

import models

BOOK_PATH = "/portal/appointments"


def _payload(doctor_id, **overrides):
    data = {
        "doctor_id": doctor_id,
        "scheduled_at": "2030-01-15T10:00:00",
        "reason": "Routine check",
    }
    data.update(overrides)
    return data


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_list_requires_auth(client):
    assert client.get(BOOK_PATH).status_code == 401


def test_doctors_requires_auth(client):
    assert client.get("/portal/doctors").status_code == 401


def test_booking_requires_auth(client):
    res = client.post(BOOK_PATH, json=_payload(1))
    assert res.status_code == 401


def test_cancel_requires_auth(client):
    assert client.patch(f"{BOOK_PATH}/1/cancel").status_code == 401


def test_non_patient_is_forbidden(client, auth_headers):
    assert client.get(BOOK_PATH, headers=auth_headers).status_code == 403
    assert client.post(BOOK_PATH, json=_payload(1), headers=auth_headers).status_code == 403


def test_patient_without_linked_record_gets_404(client, patient_headers):
    assert client.get(BOOK_PATH, headers=patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Doctors directory
# --------------------------------------------------------------------------- #
def test_lists_available_doctors(client, portal_setup):
    res = client.get("/portal/doctors", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    ids = [d["id"] for d in data]
    assert portal_setup["doctor"].id in ids
    assert all(set(d.keys()) == {"id", "full_name"} for d in data)


# --------------------------------------------------------------------------- #
# Booking
# --------------------------------------------------------------------------- #
def test_patient_can_book_appointment(client, portal_setup):
    res = client.post(
        BOOK_PATH,
        json=_payload(portal_setup["doctor"].id),
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["status"] == "scheduled"
    assert data["doctor_id"] == portal_setup["doctor"].id
    assert data["doctor_name"] == portal_setup["doctor"].full_name
    assert data["reason"] == "Routine check"
    # Patient identity is server-side only.
    assert "patient_id" not in data

    listing = client.get(BOOK_PATH, headers=portal_setup["headers_a"]).json()
    assert [a["id"] for a in listing] == [data["id"]]


def test_booking_rejects_non_doctor(client, portal_setup):
    res = client.post(
        BOOK_PATH,
        json=_payload(portal_setup["patient_a"].user_id),
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 400


def test_booking_rejects_unknown_doctor(client, portal_setup):
    res = client.post(
        BOOK_PATH, json=_payload(999999), headers=portal_setup["headers_a"]
    )
    assert res.status_code == 400


# --------------------------------------------------------------------------- #
# Cross-patient isolation
# --------------------------------------------------------------------------- #
def test_patient_lists_only_own_appointments(client, portal_setup):
    created = client.post(
        BOOK_PATH,
        json=_payload(portal_setup["doctor"].id),
        headers=portal_setup["headers_a"],
    ).json()

    b_list = client.get(BOOK_PATH, headers=portal_setup["headers_b"]).json()
    assert b_list == []

    a_list = client.get(BOOK_PATH, headers=portal_setup["headers_a"]).json()
    assert [a["id"] for a in a_list] == [created["id"]]


def test_cannot_cancel_other_patients_appointment(client, portal_setup):
    created = client.post(
        BOOK_PATH,
        json=_payload(portal_setup["doctor"].id),
        headers=portal_setup["headers_a"],
    ).json()

    res = client.patch(
        f"{BOOK_PATH}/{created['id']}/cancel", headers=portal_setup["headers_b"]
    )
    assert res.status_code == 404

    # The owner's appointment is untouched.
    still = client.get(BOOK_PATH, headers=portal_setup["headers_a"]).json()
    assert still[0]["status"] == "scheduled"


def test_cancel_unknown_appointment_returns_404(client, portal_setup):
    res = client.patch(f"{BOOK_PATH}/999999/cancel", headers=portal_setup["headers_a"])
    assert res.status_code == 404


# --------------------------------------------------------------------------- #
# Cancelling
# --------------------------------------------------------------------------- #
def test_patient_can_cancel_own_appointment(client, portal_setup):
    created = client.post(
        BOOK_PATH,
        json=_payload(portal_setup["doctor"].id),
        headers=portal_setup["headers_a"],
    ).json()

    res = client.patch(
        f"{BOOK_PATH}/{created['id']}/cancel", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 200
    assert res.json()["status"] == "cancelled"


def test_cannot_cancel_already_cancelled(client, portal_setup):
    created = client.post(
        BOOK_PATH,
        json=_payload(portal_setup["doctor"].id),
        headers=portal_setup["headers_a"],
    ).json()
    cancel_url = f"{BOOK_PATH}/{created['id']}/cancel"

    assert client.patch(cancel_url, headers=portal_setup["headers_a"]).status_code == 200
    assert client.patch(cancel_url, headers=portal_setup["headers_a"]).status_code == 409


def test_cannot_cancel_completed_appointment(client, portal_setup, db_session):
    appointment = models.Appointment(
        patient_id=portal_setup["patient_a"].id,
        doctor_id=portal_setup["doctor"].id,
        scheduled_at=datetime(2029, 6, 1, 9, 0, 0),
        reason="Completed visit",
        status="completed",
    )
    db_session.add(appointment)
    db_session.commit()
    db_session.refresh(appointment)

    res = client.patch(
        f"{BOOK_PATH}/{appointment.id}/cancel", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 409


# --------------------------------------------------------------------------- #
# Staff view
# --------------------------------------------------------------------------- #
def test_staff_can_list_appointments(client, portal_setup, auth_headers, doctor_user):
    # A physician is scoped to their own bookings, so book with the doctor we
    # then query as (``auth_headers`` logs in as ``doctor_user``).
    client.post(
        BOOK_PATH,
        json=_payload(doctor_user.id),
        headers=portal_setup["headers_a"],
    )

    res = client.get("/appointments/", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 1
    assert all("patient_name" in a and "doctor_name" in a for a in data)


def test_staff_can_filter_appointments_by_status(
    client, portal_setup, auth_headers, doctor_user
):
    client.post(
        BOOK_PATH,
        json=_payload(doctor_user.id),
        headers=portal_setup["headers_a"],
    )

    scheduled = client.get(
        "/appointments/", params={"status": "scheduled"}, headers=auth_headers
    )
    assert scheduled.status_code == 200
    assert all(a["status"] == "scheduled" for a in scheduled.json())

    cancelled = client.get(
        "/appointments/", params={"status": "cancelled"}, headers=auth_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json() == []


def test_patient_cannot_use_staff_appointments(client, portal_setup):
    res = client.get("/appointments/", headers=portal_setup["headers_a"])
    assert res.status_code == 403
