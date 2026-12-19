"""Tests for the FHIR R4 export (staff full bundle + patient filtered bundle).

The patient portal export is the security-critical surface: it must hard-filter
confidential encounters and unreleased lab results server-side.
"""
import models


def _resources(bundle, resource_type):
    return [
        entry["resource"]
        for entry in bundle["entry"]
        if entry["resource"]["resourceType"] == resource_type
    ]


def _lab_codes(bundle):
    return [
        obs.get("code", {}).get("text")
        for obs in _resources(bundle, "Observation")
        if obs.get("category", [{}])[0]
        .get("coding", [{}])[0]
        .get("code")
        == "laboratory"
    ]


# --------------------------------------------------------------------------- #
# Access control
# --------------------------------------------------------------------------- #
def test_staff_fhir_requires_auth(client, patient):
    assert client.get(f"/patients/{patient['id']}/fhir").status_code == 401


def test_portal_fhir_requires_patient_role(client, auth_headers):
    assert client.get("/portal/fhir", headers=auth_headers).status_code == 403


# --------------------------------------------------------------------------- #
# Staff export (full chart)
# --------------------------------------------------------------------------- #
def test_staff_export_returns_collection_bundle(client, auth_headers, patient, encounter):
    response = client.get(f"/patients/{patient['id']}/fhir", headers=auth_headers)
    assert response.status_code == 200, response.text
    bundle = response.json()

    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    assert bundle["total"] == len(bundle["entry"])

    patient_res = _resources(bundle, "Patient")
    assert len(patient_res) == 1
    assert patient_res[0]["identifier"][0]["value"] == "MRN-TEST-001"
    assert patient_res[0]["name"][0]["family"] == "Doe"

    encounters = _resources(bundle, "Encounter")
    assert [e["id"] for e in encounters] == [str(encounter["id"])]


def test_staff_export_includes_confidential_and_unreleased(
    client, auth_headers, patient, encounter, db_session
):
    """Staff see the whole chart, even confidential notes / unreleased labs."""
    db_session.get(models.Encounter, encounter["id"]).is_confidential = True
    db_session.add(
        models.LabOrder(
            encounter_id=encounter["id"],
            patient_id=patient["id"],
            test_name="HIV screen",
            status="completed",
            result_value="Non-reactive",
        )
    )
    db_session.commit()

    bundle = client.get(f"/patients/{patient['id']}/fhir", headers=auth_headers).json()
    assert "HIV screen" in _lab_codes(bundle)
    # The confidential encounter (and its note) is still present for staff.
    assert str(encounter["id"]) in {e["id"] for e in _resources(bundle, "Encounter")}
    assert "Rest and fluids." in str(bundle)


def test_staff_export_is_audited(client, auth_headers, super_admin_headers, patient):
    client.get(f"/patients/{patient['id']}/fhir", headers=auth_headers)
    logs = client.get(
        "/audit-logs", params={"action": "EXPORT_FHIR"}, headers=super_admin_headers
    ).json()
    event = next(log for log in logs if log["patient_id"] == patient["id"])
    assert event["details"]["scope"] == "staff"


def test_staff_export_unknown_patient(client, auth_headers):
    assert client.get("/patients/999999/fhir", headers=auth_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Patient export (strictly filtered)
# --------------------------------------------------------------------------- #
def test_portal_export_withholds_unreleased_lab_then_shows_it(
    client, portal_setup, db_session
):
    patient = portal_setup["patient_a"]
    headers = portal_setup["headers_a"]

    # The seeded CBC is completed but has never been released -> withheld.
    first = client.get("/portal/fhir", headers=headers).json()
    assert "CBC" not in _lab_codes(first)

    # Release it and it appears.
    cbc = (
        db_session.query(models.LabOrder)
        .filter_by(patient_id=patient.id, test_name="CBC")
        .one()
    )
    cbc.released_to_patient_at = models.utcnow()
    db_session.commit()

    second = client.get("/portal/fhir", headers=headers).json()
    assert "CBC" in _lab_codes(second)


def test_portal_export_hides_confidential_encounter(client, portal_setup, db_session):
    encounter_id = portal_setup["encounter_a"].id
    patient_id = portal_setup["patient_a"].id
    headers = portal_setup["headers_a"]

    encounter = db_session.get(models.Encounter, encounter_id)
    encounter.is_confidential = True
    # Release the lab so its absence is purely due to confidentiality.
    cbc = (
        db_session.query(models.LabOrder)
        .filter_by(patient_id=patient_id, test_name="CBC")
        .one()
    )
    cbc.released_to_patient_at = models.utcnow()
    db_session.commit()

    bundle = client.get("/portal/fhir", headers=headers).json()

    # The encounter, its observations and its note all vanish together.
    assert _resources(bundle, "Encounter") == []
    assert _lab_codes(bundle) == []
    assert "STAFF-ONLY NOTE" not in str(bundle)
    # The patient resource itself remains.
    assert len(_resources(bundle, "Patient")) == 1


def test_portal_export_is_self_scoped(client, portal_setup):
    bundle = client.get("/portal/fhir", headers=portal_setup["headers_b"]).json()
    patient_res = _resources(bundle, "Patient")[0]
    assert patient_res["identifier"][0]["value"] == "MRN-PORTAL-B"

    encounter_ids = {e["id"] for e in _resources(bundle, "Encounter")}
    assert str(portal_setup["encounter_a"].id) not in encounter_ids
    assert str(portal_setup["encounter_b"].id) in encounter_ids


def test_portal_export_is_audited(client, portal_setup, super_admin_headers):
    client.get("/portal/fhir", headers=portal_setup["headers_a"])
    logs = client.get(
        "/audit-logs", params={"action": "EXPORT_FHIR"}, headers=super_admin_headers
    ).json()
    event = next(
        log for log in logs if log["patient_id"] == portal_setup["patient_a"].id
    )
    assert event["details"]["scope"] == "portal"


def test_patient_without_linked_chart_gets_404(client, patient_headers):
    assert client.get("/portal/fhir", headers=patient_headers).status_code == 404
