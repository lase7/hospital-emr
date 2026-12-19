"""Tests for the Security & Compliance audit trail.

Covers the RBAC gates on ``/audit-logs`` and the patient self-scoped
``/portal/privacy/access-log``, plus the instrumentation that records every
sensitive action (chart views, lab releases, confidentiality toggles and staff
community moderation).
"""
import models


def _logs(client, headers, **params):
    response = client.get("/audit-logs", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# Access control
# --------------------------------------------------------------------------- #
def test_audit_logs_require_auth(client):
    assert client.get("/audit-logs").status_code == 401


def test_audit_logs_are_super_admin_only(client, auth_headers):
    """A doctor may not read the hospital-wide audit trail."""
    assert client.get("/audit-logs", headers=auth_headers).status_code == 403


def test_patient_cannot_read_staff_audit_logs(client, portal_setup):
    assert (
        client.get("/audit-logs", headers=portal_setup["headers_a"]).status_code == 403
    )


def test_super_admin_can_read_audit_logs(client, super_admin_headers):
    response = client.get("/audit-logs", headers=super_admin_headers)
    assert response.status_code == 200
    assert response.json() == []


# --------------------------------------------------------------------------- #
# Chart views
# --------------------------------------------------------------------------- #
def test_viewing_chart_records_a_view_event(client, auth_headers, super_admin_headers, patient):
    patient_id = patient["id"]
    assert (
        client.get(f"/patients/{patient_id}", headers=auth_headers).status_code == 200
    )

    logs = _logs(client, super_admin_headers, action="VIEW_PATIENT_CHART")
    event = next(log for log in logs if log["patient_id"] == patient_id)
    assert event["actor_role"] == "doctor"
    assert event["actor_name"] == "Dr. Test Stone"
    assert event["target_type"] == "patient"
    # The staff view enriches the row with the patient identity for follow-up.
    assert event["patient_mrn"] == "MRN-TEST-001"


def test_viewing_encounters_records_a_view_event(
    client, auth_headers, super_admin_headers, patient, encounter
):
    response = client.get(
        "/encounters/",
        params={"patient_id": patient["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 200

    logs = _logs(client, super_admin_headers, action="VIEW_PATIENT_CHART")
    assert any(log["patient_id"] == patient["id"] for log in logs)


# --------------------------------------------------------------------------- #
# Patient "Who Accessed My Chart"
# --------------------------------------------------------------------------- #
def test_patient_access_log_is_self_scoped(client, portal_setup, auth_headers):
    patient_a = portal_setup["patient_a"]
    patient_b = portal_setup["patient_b"]

    # A doctor opens both charts.
    client.get(f"/patients/{patient_a.id}", headers=auth_headers)
    client.get(f"/patients/{patient_b.id}", headers=auth_headers)

    log_a = client.get(
        "/portal/privacy/access-log", headers=portal_setup["headers_a"]
    )
    assert log_a.status_code == 200
    body_a = log_a.json()
    assert body_a, "expected at least one access event for patient A"
    # Only ever the caller's own chart, and never a raw patient id.
    assert all(entry["actor_role"] == "doctor" for entry in body_a)
    assert all("patient_id" not in entry for entry in body_a)
    assert all(entry["action"] == "VIEW_PATIENT_CHART" for entry in body_a)

    # Patient B only sees the single access to *their* chart.
    body_b = client.get(
        "/portal/privacy/access-log", headers=portal_setup["headers_b"]
    ).json()
    assert len(body_b) == 1


def test_patient_access_log_requires_patient_role(client, auth_headers):
    assert (
        client.get("/portal/privacy/access-log", headers=auth_headers).status_code == 403
    )


# --------------------------------------------------------------------------- #
# Lab release
# --------------------------------------------------------------------------- #
def _order_and_complete_lab(client, auth_headers, lab_tech_headers, encounter, test_name="CBC"):
    created = client.post(
        "/lab/",
        json={"encounter_id": encounter["id"], "test_name": test_name},
        headers=auth_headers,
    ).json()
    client.post(
        f"/lab/{created['id']}/complete",
        json={"result_value": "5.0 x10^9/L"},
        headers=lab_tech_headers,
    )
    return created


def test_lab_cannot_be_released_before_completion(client, auth_headers, lab_tech_headers, encounter):
    created = client.post(
        "/lab/",
        json={"encounter_id": encounter["id"], "test_name": "ECG"},
        headers=auth_headers,
    ).json()
    response = client.post(f"/lab/{created['id']}/release", headers=lab_tech_headers)
    assert response.status_code == 409


def test_release_lab_result_records_event_and_stamps_time(
    client, auth_headers, lab_tech_headers, super_admin_headers, encounter
):
    lab = _order_and_complete_lab(client, auth_headers, lab_tech_headers, encounter)

    response = client.post(f"/lab/{lab['id']}/release", headers=lab_tech_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["released_to_patient_at"] is not None

    # Releasing again is idempotent (the original stamp is preserved).
    again = client.post(f"/lab/{lab['id']}/release", headers=lab_tech_headers)
    assert again.status_code == 200
    assert again.json()["released_to_patient_at"] == body["released_to_patient_at"]

    logs = _logs(client, super_admin_headers, action="RELEASE_LAB_RESULT")
    assert any(log["target_id"] == str(lab["id"]) for log in logs)


def test_doctor_cannot_release_lab_result(client, auth_headers, lab_tech_headers, encounter):
    lab = _order_and_complete_lab(client, auth_headers, lab_tech_headers, encounter)
    response = client.post(f"/lab/{lab['id']}/release", headers=auth_headers)
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Confidentiality toggle
# --------------------------------------------------------------------------- #
def test_toggle_confidentiality_records_event(
    client, auth_headers, super_admin_headers, encounter
):
    response = client.post(
        f"/encounters/{encounter['id']}/confidentiality",
        json={"is_confidential": True},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_confidential"] is True

    logs = _logs(client, super_admin_headers, action="TOGGLE_CONFIDENTIAL")
    event = next(log for log in logs if log["target_id"] == str(encounter["id"]))
    assert event["details"]["is_confidential"] is True


def test_toggle_confidentiality_requires_clinical_role(
    client, lab_tech_headers, encounter
):
    response = client.post(
        f"/encounters/{encounter['id']}/confidentiality",
        json={"is_confidential": True},
        headers=lab_tech_headers,
    )
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Staff moderation
# --------------------------------------------------------------------------- #
def test_moderate_community_post_records_event(
    client, db_session, super_admin_headers, patient
):
    post = models.CommunityPost(
        author_patient_id=patient["id"], post_type="lounge", body="spam"
    )
    db_session.add(post)
    db_session.commit()
    db_session.refresh(post)

    response = client.post(
        f"/community/posts/{post.id}/moderate",
        json={"is_hidden": True, "reason": "Abusive language"},
        headers=super_admin_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_hidden"] is True

    logs = _logs(client, super_admin_headers, action="MODERATE_COMMUNITY_POST")
    event = next(log for log in logs if log["target_id"] == str(post.id))
    assert event["details"]["is_hidden"] is True


def test_moderation_requires_super_admin(client, db_session, auth_headers, patient):
    post = models.CommunityPost(
        author_patient_id=patient["id"], post_type="lounge", body="spam"
    )
    db_session.add(post)
    db_session.commit()
    db_session.refresh(post)

    response = client.post(
        f"/community/posts/{post.id}/moderate",
        json={"is_hidden": True},
        headers=auth_headers,
    )
    assert response.status_code == 403


def test_hide_circle_message_records_event(
    client, db_session, super_admin_headers, patient
):
    circle = models.HealingCircle(slug="test-room", name="Test Room")
    db_session.add(circle)
    db_session.commit()
    db_session.refresh(circle)

    message = models.CircleMessage(
        circle_id=circle.id, author_patient_id=patient["id"], body="abuse"
    )
    db_session.add(message)
    db_session.commit()
    db_session.refresh(message)

    response = client.post(
        f"/circles/messages/{message.id}/hide", headers=super_admin_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_hidden"] is True

    logs = _logs(client, super_admin_headers, action="HIDE_CIRCLE_MESSAGE")
    assert any(log["target_id"] == str(message.id) for log in logs)


# --------------------------------------------------------------------------- #
# Filtering
# --------------------------------------------------------------------------- #
def test_audit_logs_filter_by_actor_role(client, auth_headers, nurse_headers, super_admin_headers, patient):
    client.get(f"/patients/{patient['id']}", headers=auth_headers)
    client.get(f"/patients/{patient['id']}", headers=nurse_headers)

    doctors = _logs(
        client, super_admin_headers, actor_role="doctor", action="VIEW_PATIENT_CHART"
    )
    assert doctors and all(log["actor_role"] == "doctor" for log in doctors)

    nurses = _logs(
        client, super_admin_headers, actor_role="nurse", action="VIEW_PATIENT_CHART"
    )
    assert nurses and all(log["actor_role"] == "nurse" for log in nurses)
