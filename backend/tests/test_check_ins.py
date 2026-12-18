"""Tests for the Daily Mood & Spirit Check-In (Patient Community Platform, Stage 3).

Covers: auth + role gates, cross-patient ownership isolation, the daily
check-in flow (history + ``checked_in_today`` + streak), the smart support
response for flagged moods (matched scripture + suggested lounge), 1-click
care-team escalation, and the staff triage rail (alerts + acknowledge).
"""
from datetime import timedelta

import pytest

import models

PORTAL_PATH = "/portal/check-ins"
STAFF_PATH = "/check-ins"

FLAGGED = ("lonely", "overwhelmed", "tired")
POSITIVE = ("peaceful", "hopeful")

# Flagged mood -> the (scripture category, lounge slug) the support plan targets.
EXPECTED_SUPPORT = {
    "lonely": ("hope", "daily-encouragement"),
    "overwhelmed": ("peace", "chronic-care-warriors"),
    "tired": ("strength", "recovery-rehab"),
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _seed_support_content(db_session):
    """Seed the scriptures + lounges the support plans look up."""
    db_session.add_all(
        [
            models.Scripture(
                title="Plans to Give You Hope",
                reference="Jeremiah 29:11",
                text="Plans to give you hope and a future.",
                category="hope",
            ),
            models.Scripture(
                title="Hope Does Not Disappoint",
                reference="Romans 5:5",
                text="Hope does not put us to shame.",
                category="hope",
            ),
            models.Scripture(
                title="Peace Beyond Understanding",
                reference="Philippians 4:7",
                text="The peace of God guards your hearts.",
                category="peace",
            ),
            models.Scripture(
                title="Renewed Strength",
                reference="Isaiah 40:31",
                text="They will renew their strength.",
                category="strength",
            ),
            models.Lounge(
                slug="daily-encouragement",
                name="Daily Encouragement",
                description="A kind word every day.",
                category="encouragement",
                icon="Sun",
            ),
            models.Lounge(
                slug="chronic-care-warriors",
                name="Chronic Care Warriors",
                description="For those living with long-term conditions.",
                category="chronic",
                icon="HeartPulse",
            ),
            models.Lounge(
                slug="recovery-rehab",
                name="Recovery & Rehab",
                description="Cheer each other on.",
                category="recovery",
                icon="Activity",
            ),
        ]
    )
    db_session.commit()


def _check_in(client, headers, **overrides):
    payload = {"mood": "peaceful"}
    payload.update(overrides)
    return client.post(PORTAL_PATH, json=payload, headers=headers)


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_portal_requires_auth(client):
    assert client.get(PORTAL_PATH).status_code == 401
    assert client.post(PORTAL_PATH, json={"mood": "peaceful"}).status_code == 401


def test_staff_alerts_require_auth(client):
    assert client.get(f"{STAFF_PATH}/alerts").status_code == 401


def test_portal_forbidden_for_staff(client, auth_headers):
    """A doctor may not use the patient check-in widget."""
    assert client.get(PORTAL_PATH, headers=auth_headers).status_code == 403


def test_staff_alerts_forbidden_for_patient(client, portal_setup):
    assert (
        client.get(f"{STAFF_PATH}/alerts", headers=portal_setup["headers_a"]).status_code
        == 403
    )


def test_staff_alerts_forbidden_for_non_clinical_role(client, storekeeper_headers):
    assert client.get(f"{STAFF_PATH}/alerts", headers=storekeeper_headers).status_code == 403


def test_patient_without_linked_chart_gets_404(client, patient_headers):
    assert client.get(PORTAL_PATH, headers=patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Daily check-in + history
# --------------------------------------------------------------------------- #
def test_logging_a_check_in_saves_and_returns_it(client, portal_setup):
    res = _check_in(
        client,
        portal_setup["headers_a"],
        mood="hopeful",
        note="  Feeling brighter today.  ",
    )
    assert res.status_code == 201, res.text
    body = res.json()
    check_in = body["check_in"]
    assert check_in["mood"] == "hopeful"
    # Notes are trimmed.
    assert check_in["note"] == "Feeling brighter today."
    assert check_in["shared_with_care_team"] is False
    assert check_in["care_team_acknowledged_at"] is None
    # The patient's internal id is never echoed back.
    assert "patient_id" not in check_in
    # A positive mood has no escalation payload.
    assert body["support_response"] is None


def test_history_marks_checked_in_today_and_counts_streak(client, portal_setup):
    _check_in(client, portal_setup["headers_a"], mood="peaceful")

    history = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    assert history["checked_in_today"] is True
    assert history["streak"] == 1
    assert len(history["check_ins"]) == 1


def test_empty_history_is_well_formed(client, portal_setup):
    history = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    assert history == {"checked_in_today": False, "streak": 0, "check_ins": []}


def test_streak_counts_consecutive_days(client, portal_setup, db_session):
    patient = portal_setup["patient_a"]
    now = models.utcnow()
    for days_ago in (1, 2, 3):
        db_session.add(
            models.MoodCheckIn(
                patient_id=patient.id,
                mood="peaceful",
                created_at=now - timedelta(days=days_ago),
            )
        )
    db_session.commit()

    # No check-in today yet -> the streak still counts back from yesterday.
    history = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    assert history["checked_in_today"] is False
    assert history["streak"] == 3

    # Checking in today extends the streak.
    _check_in(client, portal_setup["headers_a"], mood="hopeful")
    history = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    assert history["checked_in_today"] is True
    assert history["streak"] == 4


def test_streak_breaks_after_a_missed_day(client, portal_setup, db_session):
    patient = portal_setup["patient_a"]
    now = models.utcnow()
    for days_ago in (2, 3):
        db_session.add(
            models.MoodCheckIn(
                patient_id=patient.id,
                mood="peaceful",
                created_at=now - timedelta(days=days_ago),
            )
        )
    db_session.commit()

    history = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    assert history["streak"] == 0


def test_history_is_newest_first_and_owner_scoped(client, portal_setup):
    first = _check_in(client, portal_setup["headers_a"], mood="peaceful").json()
    second = _check_in(client, portal_setup["headers_a"], mood="hopeful").json()

    listing = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    assert [row["id"] for row in listing["check_ins"]] == [
        second["check_in"]["id"],
        first["check_in"]["id"],
    ]

    # Patient B never sees patient A's check-ins.
    b_listing = client.get(PORTAL_PATH, headers=portal_setup["headers_b"]).json()
    assert b_listing["check_ins"] == []


# --------------------------------------------------------------------------- #
# Smart support response
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("mood", FLAGGED)
def test_flagged_mood_returns_support_response(client, portal_setup, db_session, mood):
    _seed_support_content(db_session)

    body = _check_in(client, portal_setup["headers_a"], mood=mood).json()
    support = body["support_response"]
    assert support is not None
    assert support["message"]
    assert support["escalation_available"] is True

    category, lounge_slug = EXPECTED_SUPPORT[mood]
    assert support["scripture"] is not None
    assert support["scripture"]["category"] == category
    assert support["suggested_lounge"] is not None
    assert support["suggested_lounge"]["slug"] == lounge_slug


@pytest.mark.parametrize("mood", POSITIVE)
def test_positive_mood_has_no_support_response(client, portal_setup, db_session, mood):
    _seed_support_content(db_session)
    body = _check_in(client, portal_setup["headers_a"], mood=mood).json()
    assert body["support_response"] is None


def test_flagged_mood_degrades_gracefully_without_content(client, portal_setup):
    """With no scriptures/lounges seeded the response is still well-formed."""
    body = _check_in(client, portal_setup["headers_a"], mood="lonely").json()
    support = body["support_response"]
    assert support is not None
    assert support["scripture"] is None
    assert support["suggested_lounge"] is None
    assert support["escalation_available"] is True


def test_invalid_mood_is_rejected(client, portal_setup):
    res = _check_in(client, portal_setup["headers_a"], mood="ecstatic")
    assert res.status_code == 422


def test_overlong_note_is_rejected(client, portal_setup):
    res = _check_in(client, portal_setup["headers_a"], note="x" * 501)
    assert res.status_code == 422


def test_blank_note_is_stored_as_none(client, portal_setup):
    body = _check_in(client, portal_setup["headers_a"], note="   ").json()
    assert body["check_in"]["note"] is None


# --------------------------------------------------------------------------- #
# 1-click escalation
# --------------------------------------------------------------------------- #
def test_escalate_a_logged_check_in(client, portal_setup):
    created = _check_in(client, portal_setup["headers_a"], mood="lonely").json()
    check_in_id = created["check_in"]["id"]
    assert created["check_in"]["shared_with_care_team"] is False

    res = client.patch(
        f"{PORTAL_PATH}/{check_in_id}/share", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 200, res.text
    assert res.json()["shared_with_care_team"] is True

    # The shared check-in now surfaces on the staff rail.
    doctor_headers = _doctor_headers(client, portal_setup)
    alerts = client.get(f"{STAFF_PATH}/alerts", headers=doctor_headers).json()
    assert [row["id"] for row in alerts] == [check_in_id]


def test_cannot_escalate_another_patients_check_in(client, portal_setup):
    created = _check_in(client, portal_setup["headers_a"], mood="lonely").json()
    check_in_id = created["check_in"]["id"]

    res = client.patch(
        f"{PORTAL_PATH}/{check_in_id}/share", headers=portal_setup["headers_b"]
    )
    assert res.status_code == 404


def test_escalate_unknown_check_in_is_404(client, portal_setup):
    res = client.patch(
        f"{PORTAL_PATH}/999999/share", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 404


def test_posting_shared_check_in_directly(client, portal_setup):
    body = _check_in(
        client, portal_setup["headers_a"], mood="overwhelmed", shared_with_care_team=True
    ).json()
    assert body["check_in"]["shared_with_care_team"] is True


# --------------------------------------------------------------------------- #
# Staff triage rail
# --------------------------------------------------------------------------- #
def _doctor_headers(client, portal_setup):
    from conftest import login_headers

    return login_headers(client, portal_setup["doctor"].email)


def test_alerts_only_show_shared_unacknowledged(client, portal_setup):
    headers_a = portal_setup["headers_a"]
    unshared = _check_in(client, headers_a, mood="tired").json()["check_in"]["id"]
    shared = _check_in(
        client,
        headers_a,
        mood="lonely",
        note="The evenings are hard.",
        shared_with_care_team=True,
    ).json()["check_in"]["id"]

    doctor_headers = _doctor_headers(client, portal_setup)
    alerts = client.get(f"{STAFF_PATH}/alerts", headers=doctor_headers).json()
    ids = [row["id"] for row in alerts]
    assert shared in ids
    assert unshared not in ids
    # Clinical staff get the patient identity + note for follow-up.
    assert alerts[0]["patient_name"] == "Alice Adams"
    assert alerts[0]["patient_mrn"] == "MRN-PORTAL-A"
    assert alerts[0]["note"] == "The evenings are hard."


def test_alerts_are_newest_first(client, portal_setup):
    headers_a = portal_setup["headers_a"]
    first = _check_in(
        client, headers_a, mood="tired", shared_with_care_team=True
    ).json()["check_in"]["id"]
    second = _check_in(
        client, headers_a, mood="lonely", shared_with_care_team=True
    ).json()["check_in"]["id"]

    doctor_headers = _doctor_headers(client, portal_setup)
    alerts = client.get(f"{STAFF_PATH}/alerts", headers=doctor_headers).json()
    assert [row["id"] for row in alerts] == [second, first]


def test_acknowledge_clears_the_alert(client, portal_setup):
    created = _check_in(
        client, portal_setup["headers_a"], mood="lonely", shared_with_care_team=True
    ).json()["check_in"]
    check_in_id = created["id"]

    doctor_headers = _doctor_headers(client, portal_setup)
    res = client.patch(f"{STAFF_PATH}/{check_in_id}/acknowledge", headers=doctor_headers)
    assert res.status_code == 200, res.text
    assert res.json()["id"] == check_in_id

    # The rail is now clear...
    assert client.get(f"{STAFF_PATH}/alerts", headers=doctor_headers).json() == []

    # ...but the patient still sees the shared check-in (and its acknowledgement).
    history = client.get(PORTAL_PATH, headers=portal_setup["headers_a"]).json()
    row = next(item for item in history["check_ins"] if item["id"] == check_in_id)
    assert row["shared_with_care_team"] is True
    assert row["care_team_acknowledged_at"] is not None


def test_acknowledge_records_the_staff_member(client, portal_setup, db_session):
    created = _check_in(
        client, portal_setup["headers_a"], mood="lonely", shared_with_care_team=True
    ).json()["check_in"]

    doctor_headers = _doctor_headers(client, portal_setup)
    client.patch(f"{STAFF_PATH}/{created['id']}/acknowledge", headers=doctor_headers)

    row = db_session.get(models.MoodCheckIn, created["id"])
    assert row.acknowledged_by_user_id == portal_setup["doctor"].id
    assert row.care_team_acknowledged_at is not None


def test_acknowledge_is_idempotent(client, portal_setup):
    created = _check_in(
        client, portal_setup["headers_a"], mood="lonely", shared_with_care_team=True
    ).json()["check_in"]
    url = f"{STAFF_PATH}/{created['id']}/acknowledge"
    doctor_headers = _doctor_headers(client, portal_setup)

    assert client.patch(url, headers=doctor_headers).status_code == 200
    assert client.patch(url, headers=doctor_headers).status_code == 200


def test_acknowledge_unshared_check_in_is_rejected(client, portal_setup):
    created = _check_in(client, portal_setup["headers_a"], mood="peaceful").json()["check_in"]
    doctor_headers = _doctor_headers(client, portal_setup)
    res = client.patch(
        f"{STAFF_PATH}/{created['id']}/acknowledge", headers=doctor_headers
    )
    assert res.status_code == 400


def test_acknowledge_unknown_check_in_is_404(client, auth_headers):
    assert client.patch(f"{STAFF_PATH}/999999/acknowledge", headers=auth_headers).status_code == 404


def test_clinical_roles_can_read_alerts(client, super_admin_headers, nurse_headers):
    assert client.get(f"{STAFF_PATH}/alerts", headers=super_admin_headers).status_code == 200
    assert client.get(f"{STAFF_PATH}/alerts", headers=nurse_headers).status_code == 200
