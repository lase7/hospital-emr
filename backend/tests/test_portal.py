"""Tests for the patient self-service portal (``/portal/**``).

Covers: auth requirements, the role gate, own-record reads, reduced (staff-safe)
schemas, completed-only lab results, and strict cross-patient isolation.
"""
import pytest

PORTAL_READ_PATHS = [
    "/portal/profile",
    "/portal/encounters",
    "/portal/vitals",
    "/portal/lab-results",
    "/portal/prescriptions",
]


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", PORTAL_READ_PATHS)
def test_portal_endpoints_require_auth(client, path):
    assert client.get(path).status_code == 401


def test_non_patient_role_is_forbidden(client, auth_headers):
    """A doctor (any non-patient role) is rejected by require_patient."""
    assert client.get("/portal/profile", headers=auth_headers).status_code == 403


def test_patient_without_linked_record_gets_404(client, patient_headers):
    """A patient login with no linked chart resolves to 404, not another's data."""
    assert client.get("/portal/profile", headers=patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Profile
# --------------------------------------------------------------------------- #
def test_patient_reads_own_profile(client, portal_setup):
    res = client.get("/portal/profile", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert data["mrn"] == "MRN-PORTAL-A"
    assert data["first_name"] == "Alice"
    # The reduced schema never exposes auth/internal fields.
    assert "hashed_password" not in data
    assert "user_id" not in data


# --------------------------------------------------------------------------- #
# Encounters
# --------------------------------------------------------------------------- #
def test_patient_lists_only_own_encounters(client, portal_setup):
    res = client.get("/portal/encounters", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["id"] == portal_setup["encounter_a"].id


def test_encounter_view_omits_staff_notes(client, portal_setup):
    res = client.get("/portal/encounters", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    assert "notes" not in res.json()[0]


def test_patient_can_read_own_encounter(client, portal_setup):
    res = client.get(
        f"/portal/encounters/{portal_setup['encounter_a'].id}",
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 200


def test_patient_cannot_read_other_patients_encounter(client, portal_setup):
    res = client.get(
        f"/portal/encounters/{portal_setup['encounter_b'].id}",
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 404


# --------------------------------------------------------------------------- #
# Vitals
# --------------------------------------------------------------------------- #
def test_vitals_are_scoped_to_own_encounters(client, portal_setup):
    res = client.get("/portal/vitals", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    assert len(res.json()) == 1

    # Filtering by another patient's encounter returns nothing, never their data.
    other = client.get(
        "/portal/vitals",
        params={"encounter_id": portal_setup["encounter_b"].id},
        headers=portal_setup["headers_a"],
    )
    assert other.status_code == 200
    assert other.json() == []


# --------------------------------------------------------------------------- #
# Lab results
# --------------------------------------------------------------------------- #
def test_lab_results_only_include_completed(client, portal_setup):
    res = client.get("/portal/lab-results", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["test_name"] == "CBC"
    assert data[0]["status"] == "completed"
    # The pending ECG order must never surface.
    assert all(item["status"] == "completed" for item in data)


# --------------------------------------------------------------------------- #
# Prescriptions
# --------------------------------------------------------------------------- #
def test_prescriptions_are_scoped_and_hide_internal_fields(client, portal_setup):
    res = client.get("/portal/prescriptions", headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["medication_name"] == "Amoxicillin"
    assert "inventory_item_id" not in data[0]
    assert "dispensed_by" not in data[0]


# --------------------------------------------------------------------------- #
# Cross-patient isolation (the other side of the coin)
# --------------------------------------------------------------------------- #
def test_each_patient_only_sees_their_own_record(client, portal_setup):
    res = client.get("/portal/encounters", headers=portal_setup["headers_b"])
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["id"] == portal_setup["encounter_b"].id

    profile = client.get("/portal/profile", headers=portal_setup["headers_b"]).json()
    assert profile["mrn"] == "MRN-PORTAL-B"
