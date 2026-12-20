"""Tests for the /worklist router (NEWS2 acuity-sorted clinical worklist).

Covers auth + role gates, the one-row-per-patient rollup (latest reading wins),
NEWS2 escalation filtering, the acuity ordering and the summary counts.
"""
from datetime import date, timedelta

import pytest

import models

WORKLIST_PATH = "/worklist"


# --------------------------------------------------------------------------- #
# Fixtures / helpers
# --------------------------------------------------------------------------- #
def _patient(db_session, mrn, first, last):
    patient = models.Patient(
        mrn=mrn,
        first_name=first,
        last_name=last,
        dob=date(1980, 1, 1),
        gender="male",
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    return patient


def _encounter(db_session, patient, doctor_id, status="open"):
    encounter = models.Encounter(
        patient_id=patient.id,
        doctor_id=doctor_id,
        chief_complaint="Review",
        status=status,
    )
    db_session.add(encounter)
    db_session.commit()
    db_session.refresh(encounter)
    return encounter


def _vitals(db_session, encounter, recorded_at=None, **overrides):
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
    if recorded_at is not None:
        record.recorded_at = recorded_at
    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)
    return record


@pytest.fixture()
def worklist_setup(db_session, doctor_user):
    """Three patients spanning the NEWS2 risk bands."""
    stable = _patient(db_session, "MRN-W-1", "Stable", "Sue")
    warn = _patient(db_session, "MRN-W-2", "Warning", "Wanda")
    crit = _patient(db_session, "MRN-W-3", "Critical", "Carl")
    now = models.utcnow()

    _vitals(db_session, _encounter(db_session, stable, doctor_user.id), recorded_at=now)
    _vitals(
        db_session,
        _encounter(db_session, warn, doctor_user.id),
        recorded_at=now - timedelta(hours=1),
        spo2=90,  # single parameter scoring 3 -> low_medium
    )
    _vitals(
        db_session,
        _encounter(db_session, crit, doctor_user.id),
        recorded_at=now - timedelta(hours=2),
        respiratory_rate=6,
        spo2=90,
        on_supplemental_oxygen=True,  # 3 + 3 + 2 -> high
    )
    return {"stable": stable, "warn": warn, "crit": crit, "doctor": doctor_user}


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_worklist_requires_auth(client):
    assert client.get(WORKLIST_PATH).status_code == 401


def test_patient_cannot_read_worklist(client, patient_headers):
    assert client.get(WORKLIST_PATH, headers=patient_headers).status_code == 403


def test_non_clinical_roles_cannot_read_worklist(
    client, storekeeper_headers, pharmacist_headers, lab_tech_headers
):
    assert client.get(WORKLIST_PATH, headers=storekeeper_headers).status_code == 403
    assert client.get(WORKLIST_PATH, headers=pharmacist_headers).status_code == 403
    assert client.get(WORKLIST_PATH, headers=lab_tech_headers).status_code == 403


def test_clinical_roles_can_read_worklist(
    client, auth_headers, nurse_headers, super_admin_headers
):
    for headers in (auth_headers, nurse_headers, super_admin_headers):
        assert client.get(WORKLIST_PATH, headers=headers).status_code == 200


# --------------------------------------------------------------------------- #
# Acuity ordering + payload
# --------------------------------------------------------------------------- #
def test_worklist_is_sorted_most_acute_first(client, auth_headers, worklist_setup):
    rows = client.get(WORKLIST_PATH, headers=auth_headers).json()
    assert [row["patient_mrn"] for row in rows] == [
        "MRN-W-3",  # high
        "MRN-W-2",  # low_medium
        "MRN-W-1",  # low
    ]
    assert [row["news2"]["risk"] for row in rows] == ["high", "low_medium", "low"]


def test_worklist_row_carries_news2_and_patient_identity(
    client, auth_headers, worklist_setup
):
    rows = client.get(WORKLIST_PATH, headers=auth_headers).json()
    top = rows[0]
    assert top["patient_name"] == "Critical Carl"
    assert top["patient_mrn"] == "MRN-W-3"
    assert top["escalation"] is True
    assert top["news2"]["score"] == 8
    assert top["news2"]["risk"] == "high"
    assert top["news2"]["escalation"] is True
    assert isinstance(top["news2"]["parameters"], list)
    # The clinical-safety flags travel alongside the score.
    assert isinstance(top["flags"], list)
    assert top["encounter_status"] == "open"


def test_only_escalations_filter(client, auth_headers, worklist_setup):
    rows = client.get(
        WORKLIST_PATH, params={"only_escalations": True}, headers=auth_headers
    ).json()
    assert [row["patient_mrn"] for row in rows] == ["MRN-W-3", "MRN-W-2"]


def test_latest_reading_per_patient_wins(client, auth_headers, db_session, worklist_setup):
    warn = worklist_setup["warn"]
    now = models.utcnow()
    # A fresh, reassuring reading supersedes the earlier low SpO2.
    _vitals(
        db_session,
        _encounter(db_session, warn, worklist_setup["doctor"].id),
        recorded_at=now + timedelta(minutes=5),
    )

    rows = client.get(WORKLIST_PATH, headers=auth_headers).json()
    warn_row = next(row for row in rows if row["patient_mrn"] == "MRN-W-2")
    assert warn_row["news2"]["risk"] == "low"
    assert warn_row["news2"]["score"] == 0
    assert warn_row["escalation"] is False


def test_limit_is_respected(client, auth_headers, worklist_setup):
    rows = client.get(WORKLIST_PATH, params={"limit": 1}, headers=auth_headers).json()
    assert len(rows) == 1
    assert rows[0]["patient_mrn"] == "MRN-W-3"


# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #
def test_summary_counts_bands_and_escalations(client, auth_headers, worklist_setup):
    summary = client.get(f"{WORKLIST_PATH}/summary", headers=auth_headers).json()
    assert summary["total"] == 3
    assert summary["escalations"] == 2
    assert summary["by_risk"]["high"] == 1
    assert summary["by_risk"]["low_medium"] == 1
    assert summary["by_risk"]["low"] == 1


def test_summary_requires_auth(client):
    assert client.get(f"{WORKLIST_PATH}/summary").status_code == 401
