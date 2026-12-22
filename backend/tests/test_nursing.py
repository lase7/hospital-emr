"""Tests for the /nursing router (SBAR handover + Nursing Ward Board).

Covers the role gates, the acuity-sorted ward board rollup (open encounters
only), the ward-essentials each row bundles, and the SBAR handover lifecycle
(create / filter / acknowledge).
"""
from datetime import date, timedelta

import pytest

import models

WARD_BOARD_PATH = "/nursing/ward-board"
HANDOVERS_PATH = "/nursing/handovers"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _patient(db_session, mrn, first, last, allergies="None known"):
    patient = models.Patient(
        mrn=mrn,
        first_name=first,
        last_name=last,
        dob=date(1985, 6, 15),
        gender="male",
        allergies=allergies,
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    return patient


def _encounter(db_session, patient, doctor_id, status="open", days_ago=0):
    encounter = models.Encounter(
        patient_id=patient.id,
        doctor_id=doctor_id,
        chief_complaint="Ward round",
        visit_date=models.utcnow() - timedelta(days=days_ago),
        status=status,
    )
    db_session.add(encounter)
    db_session.commit()
    db_session.refresh(encounter)
    return encounter


def _vitals(db_session, encounter, **overrides):
    data = dict(
        respiratory_rate=16,
        spo2=98,
        on_supplemental_oxygen=False,
        bp_systolic=120,
        bp_diastolic=80,
        heart_rate=72,
        consciousness="alert",
        temp_c=36.6,
    )
    data.update(overrides)
    record = models.Vitals(encounter_id=encounter.id, **data)
    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)
    return record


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


def _administer(db_session, prescription, patient, user_id, when=None, status="given"):
    record = models.MedicationAdministration(
        prescription_id=prescription.id,
        patient_id=patient.id,
        administered_by_user_id=user_id,
        status=status,
        dose_given="500 mg",
    )
    if when is not None:
        record.administered_at = when
    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)
    return record


def _handover(db_session, patient, author_id, acknowledged=False):
    handover = models.NursingHandover(
        patient_id=patient.id,
        author_user_id=author_id,
        shift="night",
        situation="Situation",
        background="Background",
        assessment="Assessment",
        recommendation="Recommendation",
    )
    if acknowledged:
        handover.acknowledged_at = models.utcnow()
        handover.acknowledged_by_user_id = author_id
    db_session.add(handover)
    db_session.commit()
    db_session.refresh(handover)
    return handover


@pytest.fixture()
def ward_setup(db_session, doctor_user):
    """Two ward patients (one acute) plus a discharged patient who must not show."""
    high = _patient(db_session, "MRN-NUR-1", "Heidi", "Acute", allergies="Penicillin")
    low = _patient(db_session, "MRN-NUR-2", "Liam", "Stable")
    closed = _patient(db_session, "MRN-NUR-3", "Cleo", "Discharged")

    high_enc = _encounter(db_session, high, doctor_user.id, status="open")
    high_rx_1 = _prescription(db_session, high_enc, "Amoxicillin")
    _prescription(db_session, high_enc, "Paracetamol")
    # A prescription on a *closed* encounter must not count towards the load.
    high_closed_enc = _encounter(db_session, high, doctor_user.id, status="closed")
    _prescription(db_session, high_closed_enc, "Aspirin")
    _vitals(
        db_session,
        high_enc,
        respiratory_rate=6,
        spo2=90,
        on_supplemental_oxygen=True,  # 3 + 3 + 2 -> high (score 8)
    )
    _administer(
        db_session,
        high_rx_1,
        high,
        doctor_user.id,
        when=models.utcnow() - timedelta(hours=2),
    )

    low_enc = _encounter(db_session, low, doctor_user.id, status="open")
    _prescription(db_session, low_enc, "Ibuprofen")
    _vitals(db_session, low_enc)  # all normal -> low
    pending_handover = _handover(db_session, low, doctor_user.id, acknowledged=False)

    # A discharged patient with an open-encounter-sized chart but no open visit.
    closed_enc = _encounter(db_session, closed, doctor_user.id, status="closed")
    _vitals(db_session, closed_enc)

    return {
        "doctor": doctor_user,
        "high": high,
        "low": low,
        "closed": closed,
        "high_enc": high_enc,
        "low_enc": low_enc,
        "pending_handover": pending_handover,
    }


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_ward_board_requires_auth(client):
    assert client.get(WARD_BOARD_PATH).status_code == 401


def test_handovers_require_auth(client):
    assert client.get(HANDOVERS_PATH).status_code == 401
    assert client.post(HANDOVERS_PATH, json={}).status_code == 401


def test_non_clinical_roles_cannot_read_ward_board(
    client, patient_headers, storekeeper_headers, lab_tech_headers, pharmacist_headers
):
    for headers in (
        patient_headers,
        storekeeper_headers,
        lab_tech_headers,
        pharmacist_headers,
    ):
        assert client.get(WARD_BOARD_PATH, headers=headers).status_code == 403


def test_non_clinical_roles_cannot_read_handovers(
    client, patient_headers, storekeeper_headers
):
    for headers in (patient_headers, storekeeper_headers):
        assert client.get(HANDOVERS_PATH, headers=headers).status_code == 403


def test_non_clinical_role_cannot_create_handover(client, ward_setup, storekeeper_headers):
    response = client.post(
        HANDOVERS_PATH,
        json={
            "patient_id": ward_setup["low"].id,
            "shift": "day",
            "situation": "S",
            "background": "B",
            "assessment": "A",
            "recommendation": "R",
        },
        headers=storekeeper_headers,
    )
    assert response.status_code == 403


def test_clinical_roles_can_read_ward_board(
    client, ward_setup, auth_headers, nurse_headers, super_admin_headers
):
    for headers in (auth_headers, nurse_headers, super_admin_headers):
        assert client.get(WARD_BOARD_PATH, headers=headers).status_code == 200


# --------------------------------------------------------------------------- #
# Ward board
# --------------------------------------------------------------------------- #
def test_ward_board_only_includes_open_encounters_sorted_by_acuity(
    client, ward_setup, auth_headers
):
    rows = client.get(WARD_BOARD_PATH, headers=auth_headers).json()
    assert [row["patient_mrn"] for row in rows] == ["MRN-NUR-1", "MRN-NUR-2"]
    assert [row["news2_risk"] for row in rows] == ["high", "low"]
    assert rows[0]["news2_score"] == 8
    assert rows[0]["escalation"] is True
    assert rows[1]["news2_score"] == 0
    assert rows[1]["escalation"] is False


def test_ward_board_row_bundles_ward_essentials(client, ward_setup, auth_headers):
    rows = client.get(WARD_BOARD_PATH, headers=auth_headers).json()
    high_row = rows[0]
    low_row = rows[1]

    assert high_row["patient_name"] == "Heidi Acute"
    assert high_row["allergies"] == "Penicillin"
    assert high_row["has_allergies"] is True
    # 2 active meds on the open encounter; the closed-encounter Rx is excluded.
    assert high_row["active_medication_count"] == 2
    assert high_row["last_medication_administered_at"] is not None
    assert high_row["has_unacknowledged_handover"] is False
    assert high_row["encounter_status"] == "open"

    assert low_row["has_allergies"] is False
    assert low_row["active_medication_count"] == 1
    assert low_row["last_medication_administered_at"] is None
    assert low_row["has_unacknowledged_handover"] is True


def test_ward_board_limit(client, ward_setup, auth_headers):
    rows = client.get(
        WARD_BOARD_PATH, params={"limit": 1}, headers=auth_headers
    ).json()
    assert len(rows) == 1
    assert rows[0]["patient_mrn"] == "MRN-NUR-1"


# --------------------------------------------------------------------------- #
# SBAR handovers
# --------------------------------------------------------------------------- #
def test_create_handover(client, ward_setup, nurse_headers):
    response = client.post(
        HANDOVERS_PATH,
        json={
            "patient_id": ward_setup["high"].id,
            "shift": "evening",
            "situation": "New chest pain",
            "background": "Known angina",
            "assessment": "Possible unstable angina",
            "recommendation": "Urgent medical review",
        },
        headers=nurse_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["patient_id"] == ward_setup["high"].id
    assert body["patient_name"] == "Heidi Acute"
    assert body["author_name"] == "Nurse"
    assert body["shift"] == "evening"
    assert body["is_acknowledged"] is False
    assert body["acknowledged_at"] is None


def test_create_handover_unknown_patient_is_404(client, nurse_headers):
    response = client.post(
        HANDOVERS_PATH,
        json={
            "patient_id": 999999,
            "shift": "day",
            "situation": "S",
            "background": "B",
            "assessment": "A",
            "recommendation": "R",
        },
        headers=nurse_headers,
    )
    assert response.status_code == 404


def test_create_handover_blank_field_is_422(client, ward_setup, nurse_headers):
    response = client.post(
        HANDOVERS_PATH,
        json={
            "patient_id": ward_setup["high"].id,
            "shift": "day",
            "situation": "   ",
            "background": "B",
            "assessment": "A",
            "recommendation": "R",
        },
        headers=nurse_headers,
    )
    assert response.status_code == 422


def test_handovers_filter_by_patient(client, ward_setup, nurse_headers):
    rows = client.get(
        HANDOVERS_PATH,
        params={"patient_id": ward_setup["low"].id},
        headers=nurse_headers,
    ).json()
    assert len(rows) == 1
    assert rows[0]["patient_id"] == ward_setup["low"].id


def test_handovers_unacknowledged_only_filter(client, ward_setup, auth_headers, nurse_headers):
    # Acknowledge the existing pending handover, then add one that stays open.
    handover_id = ward_setup["pending_handover"].id
    client.patch(
        f"{HANDOVERS_PATH}/{handover_id}/acknowledge", headers=nurse_headers
    )
    client.post(
        HANDOVERS_PATH,
        json={
            "patient_id": ward_setup["high"].id,
            "shift": "day",
            "situation": "S",
            "background": "B",
            "assessment": "A",
            "recommendation": "R",
        },
        headers=nurse_headers,
    )
    rows = client.get(
        HANDOVERS_PATH,
        params={"unacknowledged_only": True},
        headers=auth_headers,
    ).json()
    assert len(rows) == 1
    assert rows[0]["patient_id"] == ward_setup["high"].id
    assert rows[0]["is_acknowledged"] is False


def test_acknowledge_handover(client, ward_setup, nurse_headers):
    handover_id = ward_setup["pending_handover"].id
    response = client.patch(
        f"{HANDOVERS_PATH}/{handover_id}/acknowledge", headers=nurse_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_acknowledged"] is True
    assert body["acknowledged_at"] is not None
    assert body["acknowledged_by_name"] == "Nurse"

    # Idempotent: a second acknowledgement does not error.
    again = client.patch(
        f"{HANDOVERS_PATH}/{handover_id}/acknowledge", headers=nurse_headers
    )
    assert again.status_code == 200
    assert again.json()["acknowledged_at"] == body["acknowledged_at"]


def test_acknowledge_unknown_handover_is_404(client, nurse_headers):
    response = client.patch(
        f"{HANDOVERS_PATH}/999999/acknowledge", headers=nurse_headers
    )
    assert response.status_code == 404


def test_acknowledging_clears_ward_board_flag(client, ward_setup, nurse_headers, auth_headers):
    handover_id = ward_setup["pending_handover"].id
    client.patch(
        f"{HANDOVERS_PATH}/{handover_id}/acknowledge", headers=nurse_headers
    )
    rows = client.get(WARD_BOARD_PATH, headers=auth_headers).json()
    low_row = next(row for row in rows if row["patient_mrn"] == "MRN-NUR-2")
    assert low_row["has_unacknowledged_handover"] is False
