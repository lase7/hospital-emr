"""Tests for the eMAR routes (electronic Medication Administration Record).

Covers the role gate, the active-prescription read model (history + last
timestamp), and the write rules: ownership, active-prescription-only, and the
"reason required when refused/held" clinical-safety guard. Also asserts the
write is recorded in the audit trail.
"""
from datetime import date

import pytest

import models

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _patient(db_session, mrn, first="Emmy", last="Marr", allergies="None known"):
    patient = models.Patient(
        mrn=mrn,
        first_name=first,
        last_name=last,
        dob=date(1979, 4, 4),
        gender="female",
        allergies=allergies,
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    return patient


def _encounter(db_session, patient, doctor_id, status="open"):
    encounter = models.Encounter(
        patient_id=patient.id,
        doctor_id=doctor_id,
        chief_complaint="Ward round",
        status=status,
    )
    db_session.add(encounter)
    db_session.commit()
    db_session.refresh(encounter)
    return encounter


def _prescription(db_session, encounter, medication="Amoxicillin"):
    prescription = models.Prescription(
        encounter_id=encounter.id,
        medication_name=medication,
        dosage="500 mg",
        frequency="three times daily",
        duration_days=7,
        quantity=21,
    )
    db_session.add(prescription)
    db_session.commit()
    db_session.refresh(prescription)
    return prescription


@pytest.fixture()
def emar_setup(db_session, doctor_user):
    """A patient with an open (active) and a closed (inactive) prescription."""
    patient = _patient(db_session, "MRN-EMAR-1", allergies="Penicillin")
    open_encounter = _encounter(db_session, patient, doctor_user.id, status="open")
    active_rx = _prescription(db_session, open_encounter, "Amoxicillin")

    closed_encounter = _encounter(db_session, patient, doctor_user.id, status="closed")
    inactive_rx = _prescription(db_session, closed_encounter, "Paracetamol")

    other_patient = _patient(db_session, "MRN-EMAR-2", first="Other", last="Person")
    other_rx = _prescription(
        db_session,
        _encounter(db_session, other_patient, doctor_user.id, status="open"),
        "Metformin",
    )

    return {
        "patient": patient,
        "active_rx": active_rx,
        "inactive_rx": inactive_rx,
        "other_patient": other_patient,
        "other_rx": other_rx,
    }


def _emar_path(patient_id):
    return f"/patients/{patient_id}/emar"


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_emar_requires_auth(client, emar_setup):
    assert client.get(_emar_path(emar_setup["patient"].id)).status_code == 401


def test_non_clinical_roles_cannot_read_emar(
    client,
    emar_setup,
    patient_headers,
    storekeeper_headers,
    lab_tech_headers,
    pharmacist_headers,
):
    path = _emar_path(emar_setup["patient"].id)
    for headers in (
        patient_headers,
        storekeeper_headers,
        lab_tech_headers,
        pharmacist_headers,
    ):
        assert client.get(path, headers=headers).status_code == 403


def test_clinical_roles_can_read_emar(
    client, emar_setup, auth_headers, nurse_headers, super_admin_headers
):
    path = _emar_path(emar_setup["patient"].id)
    for headers in (auth_headers, nurse_headers, super_admin_headers):
        assert client.get(path, headers=headers).status_code == 200


def test_non_clinical_role_cannot_log_administration(client, emar_setup, storekeeper_headers):
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={"prescription_id": emar_setup["active_rx"].id, "status": "given"},
        headers=storekeeper_headers,
    )
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Read model
# --------------------------------------------------------------------------- #
def test_emar_lists_only_active_prescriptions(client, emar_setup, auth_headers):
    rows = client.get(
        _emar_path(emar_setup["patient"].id), headers=auth_headers
    ).json()
    assert len(rows) == 1
    assert rows[0]["prescription"]["id"] == emar_setup["active_rx"].id
    assert rows[0]["prescription"]["medication_name"] == "Amoxicillin"
    assert rows[0]["administrations"] == []
    assert rows[0]["last_administered_at"] is None
    assert rows[0]["last_status"] is None


def test_emar_unknown_patient_is_404(client, auth_headers):
    assert client.get("/patients/999999/emar", headers=auth_headers).status_code == 404


def test_emar_reports_history_and_last_timestamp(client, emar_setup, auth_headers):
    path = _emar_path(emar_setup["patient"].id)
    rx_id = emar_setup["active_rx"].id

    client.post(
        path,
        json={"prescription_id": rx_id, "status": "given", "dose_given": "500 mg"},
        headers=auth_headers,
    )
    client.post(
        path,
        json={"prescription_id": rx_id, "status": "given", "dose_given": "500 mg"},
        headers=auth_headers,
    )

    row = client.get(path, headers=auth_headers).json()[0]
    assert len(row["administrations"]) == 2
    # Newest first.
    assert row["administrations"][0]["status"] == "given"
    assert row["last_administered_at"] is not None
    assert row["last_status"] == "given"


# --------------------------------------------------------------------------- #
# Write rules
# --------------------------------------------------------------------------- #
def test_log_administration_records_event(client, emar_setup, auth_headers):
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={
            "prescription_id": emar_setup["active_rx"].id,
            "status": "given",
            "dose_given": "500 mg",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "given"
    assert body["dose_given"] == "500 mg"
    assert body["prescription_id"] == emar_setup["active_rx"].id
    assert body["patient_id"] == emar_setup["patient"].id
    assert body["administered_by_name"] == "Dr. Test Stone"
    assert body["administered_at"] is not None


def test_refused_requires_a_reason(client, emar_setup, auth_headers):
    path = _emar_path(emar_setup["patient"].id)
    payload = {"prescription_id": emar_setup["active_rx"].id, "status": "refused"}

    no_reason = client.post(path, json=payload, headers=auth_headers)
    assert no_reason.status_code == 400
    assert "reason" in no_reason.json()["detail"].lower()

    with_reason = client.post(
        path,
        json={**payload, "notes": "Patient asleep, declined to wake."},
        headers=auth_headers,
    )
    assert with_reason.status_code == 201
    assert with_reason.json()["status"] == "refused"
    assert with_reason.json()["notes"] == "Patient asleep, declined to wake."


def test_held_requires_a_reason(client, emar_setup, auth_headers):
    path = _emar_path(emar_setup["patient"].id)
    payload = {"prescription_id": emar_setup["active_rx"].id, "status": "held"}
    assert client.post(path, json=payload, headers=auth_headers).status_code == 400


def test_blank_reason_is_rejected(client, emar_setup, auth_headers):
    # A whitespace-only reason is cleaned to ``None`` by the schema, so the
    # router still rejects it as a missing reason.
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={
            "prescription_id": emar_setup["active_rx"].id,
            "status": "held",
            "notes": "   ",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_prescription_from_another_patient_is_rejected(client, emar_setup, auth_headers):
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={"prescription_id": emar_setup["other_rx"].id, "status": "given"},
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "belong" in response.json()["detail"].lower()


def test_inactive_prescription_is_rejected(client, emar_setup, auth_headers):
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={"prescription_id": emar_setup["inactive_rx"].id, "status": "given"},
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "active" in response.json()["detail"].lower()


def test_unknown_prescription_is_404(client, emar_setup, auth_headers):
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={"prescription_id": 999999, "status": "given"},
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_unknown_patient_is_404(client, emar_setup, auth_headers):
    response = client.post(
        _emar_path(999999),
        json={"prescription_id": emar_setup["active_rx"].id, "status": "given"},
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_invalid_status_is_rejected_by_schema(client, emar_setup, auth_headers):
    response = client.post(
        _emar_path(emar_setup["patient"].id),
        json={"prescription_id": emar_setup["active_rx"].id, "status": "teleported"},
        headers=auth_headers,
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
def test_logging_a_dose_is_audited(client, emar_setup, auth_headers, db_session):
    client.post(
        _emar_path(emar_setup["patient"].id),
        json={"prescription_id": emar_setup["active_rx"].id, "status": "given"},
        headers=auth_headers,
    )
    entry = (
        db_session.query(models.AuditLog)
        .filter(models.AuditLog.action == "LOG_EMAR_ADMINISTRATION")
        .one()
    )
    assert entry.target_type == "prescription"
    assert entry.target_id == str(emar_setup["active_rx"].id)
    assert entry.patient_id == emar_setup["patient"].id
    assert entry.details["status"] == "given"
