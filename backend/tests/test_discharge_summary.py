"""Tests for the discharge summary / TTO workflow (``/discharge-summaries``).

Covers the clinical role gates, auto-suggested drafts, signing (lock + release +
audit), signed immutability, and the strict patient-portal filter
(``status == "signed"`` AND ``released_to_patient_at IS NOT NULL``).
"""


def _create(client, headers, patient_id, **overrides):
    payload = dict(overrides)
    response = client.post(
        f"/patients/{patient_id}/discharge-summaries", json=payload, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _sign(client, headers, summary_id, release_to_patient=True):
    return client.post(
        f"/discharge-summaries/{summary_id}/sign",
        json={"release_to_patient": release_to_patient},
        headers=headers,
    )


# --------------------------------------------------------------------------- #
# Access control
# --------------------------------------------------------------------------- #
def test_list_requires_auth(client, portal_setup):
    patient_id = portal_setup["patient_a"].id
    assert client.get(f"/patients/{patient_id}/discharge-summaries").status_code == 401


def test_create_requires_clinical_role(client, lab_tech_headers, portal_setup):
    """A lab tech (not a prescribing role) may not start a summary."""
    patient_id = portal_setup["patient_a"].id
    response = client.post(
        f"/patients/{patient_id}/discharge-summaries", json={}, headers=lab_tech_headers
    )
    assert response.status_code == 403


def test_patient_forbidden_from_staff_list(client, portal_setup):
    patient_id = portal_setup["patient_a"].id
    response = client.get(
        f"/patients/{patient_id}/discharge-summaries",
        headers=portal_setup["headers_a"],
    )
    assert response.status_code == 403


def test_create_for_unknown_patient_is_404(client, auth_headers):
    response = client.post(
        "/patients/999999/discharge-summaries", json={}, headers=auth_headers
    )
    assert response.status_code == 404


# --------------------------------------------------------------------------- #
# Draft creation & auto-suggestion
# --------------------------------------------------------------------------- #
def test_create_draft_autosuggests_latest_diagnosis(client, auth_headers, portal_setup):
    patient = portal_setup["patient_a"]
    summary = _create(client, auth_headers, patient.id)

    assert summary["status"] == "draft"
    assert summary["patient_id"] == patient.id
    assert summary["primary_diagnosis"] == "Healthy"
    assert summary["encounter_id"] == portal_setup["encounter_a"].id
    assert summary["signed_at"] is None
    assert summary["tto_medications"] == []
    # The staff view enriches the row with the patient identity.
    assert summary["patient_name"] == "Alice Adams"
    assert summary["patient_mrn"] == "MRN-PORTAL-A"


def test_create_draft_autosuggests_tto_medications(client, auth_headers, portal_setup):
    encounter_id = portal_setup["encounter_a"].id
    rx = client.post(
        "/prescriptions/",
        json={
            "encounter_id": encounter_id,
            "medication_name": "Paracetamol",
            "dosage": "1 g",
            "is_tto": True,
        },
        headers=auth_headers,
    ).json()

    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    assert rx["id"] in summary["tto_medication_ids"]
    assert [med["medication_name"] for med in summary["tto_medications"]] == ["Paracetamol"]


def test_explicit_fields_override_suggestions(client, auth_headers, portal_setup):
    summary = _create(
        client,
        auth_headers,
        portal_setup["patient_a"].id,
        primary_diagnosis="Clinician-entered diagnosis",
        clinical_summary="Seen today.",
    )
    assert summary["primary_diagnosis"] == "Clinician-entered diagnosis"
    assert summary["clinical_summary"] == "Seen today."


def test_list_returns_patient_summaries(client, auth_headers, portal_setup):
    patient_id = portal_setup["patient_a"].id
    _create(client, auth_headers, patient_id)
    _create(client, auth_headers, patient_id)

    response = client.get(
        f"/patients/{patient_id}/discharge-summaries", headers=auth_headers
    )
    assert response.status_code == 200
    assert len(response.json()) == 2


# --------------------------------------------------------------------------- #
# Editing a draft
# --------------------------------------------------------------------------- #
def test_patch_updates_a_draft(client, auth_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    response = client.patch(
        f"/discharge-summaries/{summary['id']}",
        json={"clinical_summary": "Amended summary.", "follow_up_plan": "GP in 1 week."},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["clinical_summary"] == "Amended summary."
    assert body["follow_up_plan"] == "GP in 1 week."
    # Untouched fields are preserved.
    assert body["primary_diagnosis"] == "Healthy"


def test_patch_unknown_summary_is_404(client, auth_headers):
    response = client.patch(
        "/discharge-summaries/999999", json={"clinical_summary": "x"}, headers=auth_headers
    )
    assert response.status_code == 404


# --------------------------------------------------------------------------- #
# Signing
# --------------------------------------------------------------------------- #
def test_sign_locks_and_releases(client, auth_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    response = _sign(client, auth_headers, summary["id"], release_to_patient=True)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "signed"
    assert body["signed_at"] is not None
    assert body["released_to_patient_at"] is not None
    assert body["signed_by_name"] == "Dr. Test Stone"


def test_sign_without_release_keeps_it_private(client, auth_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    body = _sign(client, auth_headers, summary["id"], release_to_patient=False).json()
    assert body["status"] == "signed"
    assert body["signed_at"] is not None
    assert body["released_to_patient_at"] is None


def test_signed_summary_is_immutable(client, auth_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    _sign(client, auth_headers, summary["id"])

    response = client.patch(
        f"/discharge-summaries/{summary['id']}",
        json={"clinical_summary": "try to change"},
        headers=auth_headers,
    )
    assert response.status_code == 409, response.text


def test_cannot_sign_twice(client, auth_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    assert _sign(client, auth_headers, summary["id"]).status_code == 200
    assert _sign(client, auth_headers, summary["id"]).status_code == 409


def test_nurse_cannot_sign(client, auth_headers, nurse_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    response = _sign(client, nurse_headers, summary["id"])
    assert response.status_code == 403


def test_super_admin_can_sign(client, auth_headers, super_admin_headers, portal_setup):
    summary = _create(client, auth_headers, portal_setup["patient_a"].id)
    response = _sign(client, super_admin_headers, summary["id"])
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "signed"


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
def test_sign_records_audit_event(
    client, auth_headers, super_admin_headers, portal_setup
):
    patient = portal_setup["patient_a"]
    summary = _create(client, auth_headers, patient.id)
    _sign(client, auth_headers, summary["id"])

    logs = client.get(
        "/audit-logs",
        params={"action": "SIGN_DISCHARGE_SUMMARY"},
        headers=super_admin_headers,
    ).json()
    event = next(log for log in logs if log["target_id"] == str(summary["id"]))
    assert event["patient_id"] == patient.id
    assert event["actor_role"] == "doctor"
    assert event["details"]["released_to_patient"] is True


# --------------------------------------------------------------------------- #
# Patient portal — strict filtering + isolation
# --------------------------------------------------------------------------- #
def test_portal_requires_patient_role(client, auth_headers):
    assert (
        client.get("/portal/discharge-summaries", headers=auth_headers).status_code == 403
    )


def test_portal_only_shows_signed_and_released(client, auth_headers, portal_setup):
    patient_id = portal_setup["patient_a"].id

    # A draft must never surface.
    _create(client, auth_headers, patient_id)

    # A signed-but-not-released summary must also stay hidden.
    hidden = _create(client, auth_headers, patient_id)
    _sign(client, auth_headers, hidden["id"], release_to_patient=False)

    assert client.get(
        "/portal/discharge-summaries", headers=portal_setup["headers_a"]
    ).json() == []

    # A signed *and* released summary is visible, with a reduced schema.
    shown = _create(client, auth_headers, patient_id)
    _sign(client, auth_headers, shown["id"], release_to_patient=True)

    data = client.get(
        "/portal/discharge-summaries", headers=portal_setup["headers_a"]
    ).json()
    assert len(data) == 1
    assert data[0]["id"] == shown["id"]
    assert data[0]["signed_at"] is not None
    # Reduced schema never leaks the author / patient identity.
    assert "patient_id" not in data[0]
    assert "author_user_id" not in data[0]
    assert "signed_by_user_id" not in data[0]


def test_portal_isolation_between_patients(client, auth_headers, portal_setup):
    # Patient A gets a released summary; patient B must not see it.
    patient_a = portal_setup["patient_a"]
    summary = _create(client, auth_headers, patient_a.id)
    _sign(client, auth_headers, summary["id"], release_to_patient=True)

    assert (
        len(client.get("/portal/discharge-summaries", headers=portal_setup["headers_a"]).json())
        == 1
    )
    assert (
        client.get("/portal/discharge-summaries", headers=portal_setup["headers_b"]).json()
        == []
    )


def test_portal_includes_tto_medications(client, auth_headers, portal_setup):
    encounter_id = portal_setup["encounter_a"].id
    client.post(
        "/prescriptions/",
        json={
            "encounter_id": encounter_id,
            "medication_name": "Ramipril",
            "dosage": "5 mg",
            "is_tto": True,
        },
        headers=auth_headers,
    )
    patient_id = portal_setup["patient_a"].id
    summary = _create(client, auth_headers, patient_id)
    _sign(client, auth_headers, summary["id"], release_to_patient=True)

    data = client.get(
        "/portal/discharge-summaries", headers=portal_setup["headers_a"]
    ).json()
    meds = data[0]["tto_medications"]
    assert [med["medication_name"] for med in meds] == ["Ramipril"]
    assert meds[0]["dosage"] == "5 mg"
