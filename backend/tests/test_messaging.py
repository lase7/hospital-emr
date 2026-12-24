"""Tests for Care Team & Peer Buddy messaging (``/portal/messages``, ``/messages``).

Covers: auth + role gates, the participant-only access rule, care-team identity
(staff name + role), peer-buddy opt-in enforcement and anonymity (no real
name / email / MRN ever leaks), unread counts, the mute toggle, conversation
reuse, and the staff desk.
"""
import json
from datetime import date

import pytest

import models
from conftest import create_user, login_headers

PORTAL_READ_PATHS = [
    "/portal/messages/conversations",
    "/portal/messages/staff",
    "/portal/messages/community",
]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _opt_in(client, headers, handle, color="brand"):
    """Join the community (accept guidelines + pick a pseudonymous handle)."""
    res = client.put(
        "/portal/community/profile",
        json={
            "display_handle": handle,
            "avatar_color": color,
            "opted_in": True,
            "accepted_guidelines": True,
        },
        headers=headers,
    )
    assert res.status_code == 200, res.text
    return res.json()


def _start_care_team(client, headers, staff_user_id, message=None):
    payload = {"conversation_type": "care_team", "staff_user_id": staff_user_id}
    if message:
        payload["message"] = message
    return client.post("/portal/messages/conversations", json=payload, headers=headers)


def _start_peer_buddy(client, headers, handle, message=None):
    payload = {"conversation_type": "peer_buddy", "peer_handle": handle}
    if message:
        payload["message"] = message
    return client.post("/portal/messages/conversations", json=payload, headers=headers)


def _blob(response):
    """The whole response body as a string, for leak assertions."""
    return json.dumps(response.json())


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", PORTAL_READ_PATHS)
def test_portal_messaging_requires_auth(client, path):
    assert client.get(path).status_code == 401


def test_portal_messaging_forbidden_for_staff(client, auth_headers):
    """A doctor may not use the patient messaging inbox."""
    assert client.get("/portal/messages/conversations", headers=auth_headers).status_code == 403


def test_staff_desk_requires_auth(client):
    assert client.get("/messages/conversations").status_code == 401


def test_staff_desk_forbidden_for_patient(client, portal_setup):
    assert (
        client.get("/messages/conversations", headers=portal_setup["headers_a"]).status_code
        == 403
    )


def test_staff_desk_open_to_every_staff_role(client, storekeeper_headers):
    """Every staff role may use the care-team messaging desk."""
    assert (
        client.get("/messages/conversations", headers=storekeeper_headers).status_code
        == 200
    )


def test_patient_without_linked_chart_gets_404(client, patient_headers):
    assert (
        client.get("/portal/messages/conversations", headers=patient_headers).status_code
        == 404
    )


# --------------------------------------------------------------------------- #
# Care Team — happy path
# --------------------------------------------------------------------------- #
def test_patient_starts_care_team_chat(client, portal_setup):
    doctor = portal_setup["doctor"]
    res = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Hello doctor"
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["conversation_type"] == "care_team"
    # The patient sees the staff member's real name and role.
    assert data["counterpart"]["display_name"] == doctor.full_name
    assert data["counterpart"]["role"] == "doctor"
    assert data["counterpart"]["is_staff"] is True


def test_care_team_conversation_is_reused(client, portal_setup):
    doctor = portal_setup["doctor"]
    first = _start_care_team(client, portal_setup["headers_a"], doctor.id).json()
    second = _start_care_team(client, portal_setup["headers_a"], doctor.id).json()
    assert first["id"] == second["id"]


def test_care_team_requires_staff_user_id(client, portal_setup):
    res = client.post(
        "/portal/messages/conversations",
        json={"conversation_type": "care_team"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 400


def test_care_team_rejects_unknown_staff(client, portal_setup):
    """A non-existent staff id is rejected."""
    res = client.post(
        "/portal/messages/conversations",
        json={"conversation_type": "care_team", "staff_user_id": 9999},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 400


def test_care_team_rejects_non_staff_target(client, portal_setup):
    """A patient cannot open a care-team chat with another patient's login."""
    patient_b = portal_setup["patient_b"]
    assert patient_b.user_id is not None
    res = client.post(
        "/portal/messages/conversations",
        json={"conversation_type": "care_team", "staff_user_id": patient_b.user_id},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 400


def test_patient_sends_and_reads_messages(client, portal_setup):
    doctor = portal_setup["doctor"]
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="First message"
    ).json()

    res = client.post(
        f"/portal/messages/conversations/{conversation['id']}/messages",
        json={"body": "Second message"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 201, res.text
    assert res.json()["is_mine"] is True

    thread = client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_a"],
    ).json()
    bodies = [m["body"] for m in thread["messages"]]
    assert bodies == ["First message", "Second message"]
    assert all(m["is_mine"] for m in thread["messages"])


def test_blank_message_is_rejected(client, portal_setup):
    doctor = portal_setup["doctor"]
    conversation = _start_care_team(client, portal_setup["headers_a"], doctor.id).json()
    res = client.post(
        f"/portal/messages/conversations/{conversation['id']}/messages",
        json={"body": "   "},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 422


# --------------------------------------------------------------------------- #
# Staff desk
# --------------------------------------------------------------------------- #
def test_staff_lists_and_replies(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Question for you"
    ).json()

    listing = client.get("/messages/conversations", headers=staff_headers)
    assert listing.status_code == 200, listing.text
    rows = listing.json()
    assert len(rows) == 1
    assert rows[0]["id"] == conversation["id"]
    assert rows[0]["patient_name"] == "Alice Adams"
    assert rows[0]["patient_mrn"] == "MRN-PORTAL-A"

    reply = client.post(
        f"/messages/conversations/{conversation['id']}/messages",
        json={"body": "Here is my answer"},
        headers=staff_headers,
    )
    assert reply.status_code == 201, reply.text
    assert reply.json()["sender_name"] == doctor.full_name
    assert reply.json()["sender_role"] == "doctor"

    # The patient now sees the reply, correctly flagged as not theirs.
    thread = client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_a"],
    ).json()
    assert thread["messages"][-1]["body"] == "Here is my answer"
    assert thread["messages"][-1]["is_mine"] is False


def test_unread_count_tracks_and_clears(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Hi"
    ).json()

    # The staff reply is unread for the patient.
    client.post(
        f"/messages/conversations/{conversation['id']}/messages",
        json={"body": "Reply from staff"},
        headers=staff_headers,
    )
    inbox = client.get(
        "/portal/messages/conversations", headers=portal_setup["headers_a"]
    ).json()
    row = next(item for item in inbox if item["id"] == conversation["id"])
    assert row["unread_count"] == 1
    assert row["last_message_preview"] == "Reply from staff"

    # Reading the thread marks it read.
    client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_a"],
    )
    inbox = client.get(
        "/portal/messages/conversations", headers=portal_setup["headers_a"]
    ).json()
    row = next(item for item in inbox if item["id"] == conversation["id"])
    assert row["unread_count"] == 0


def test_unread_count_requires_auth(client):
    assert client.get("/portal/messages/unread-count").status_code == 401
    assert client.get("/messages/unread-count").status_code == 401


def test_unread_count_role_gates(client, portal_setup, auth_headers, storekeeper_headers):
    # The staff desk rejects patients; the portal rejects staff.
    assert (
        client.get(
            "/messages/unread-count", headers=portal_setup["headers_a"]
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/portal/messages/unread-count", headers=auth_headers
        ).status_code
        == 403
    )
    # Every staff role (including the non-clinical storekeeper) has a desk.
    assert (
        client.get(
            "/messages/unread-count", headers=storekeeper_headers
        ).status_code
        == 200
    )


def test_portal_unread_count_requires_linked_chart(client, patient_headers):
    assert (
        client.get("/portal/messages/unread-count", headers=patient_headers).status_code
        == 404
    )


def test_portal_unread_count_tracks_and_clears(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Hi"
    ).json()

    # A staff reply is unread for the patient.
    client.post(
        f"/messages/conversations/{conversation['id']}/messages",
        json={"body": "Reply from staff"},
        headers=staff_headers,
    )
    count = client.get(
        "/portal/messages/unread-count", headers=portal_setup["headers_a"]
    ).json()
    assert count["unread_count"] == 1

    # Opening the thread marks it read -> the badge clears.
    client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_a"],
    )
    count = client.get(
        "/portal/messages/unread-count", headers=portal_setup["headers_a"]
    ).json()
    assert count["unread_count"] == 0


def test_staff_unread_count_tracks_and_clears(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Question"
    ).json()

    # The patient's message is unread for the doctor.
    count = client.get("/messages/unread-count", headers=staff_headers).json()
    assert count["unread_count"] == 1

    client.get(f"/messages/conversations/{conversation['id']}", headers=staff_headers)
    count = client.get("/messages/unread-count", headers=staff_headers).json()
    assert count["unread_count"] == 0


def test_unread_count_ignores_own_messages(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    _start_care_team(client, portal_setup["headers_a"], doctor.id, message="Hello")

    # A message the sender wrote is never unread for them...
    patient_count = client.get(
        "/portal/messages/unread-count", headers=portal_setup["headers_a"]
    ).json()
    assert patient_count["unread_count"] == 0
    # ...but it is unread for the recipient.
    staff_count = client.get("/messages/unread-count", headers=staff_headers).json()
    assert staff_count["unread_count"] == 1


def test_muted_conversation_does_not_hide_other_unread(
    client, db_session, portal_setup
):
    """Muting one thread must never zero out unread messages in another."""
    doctor = portal_setup["doctor"]
    nurse = create_user(db_session, "nurse", email="unread.nurse@test.local")
    patient_headers = portal_setup["headers_a"]
    doctor_headers = login_headers(client, doctor.email)
    nurse_headers = login_headers(client, nurse.email)

    muted_conv = _start_care_team(client, patient_headers, doctor.id).json()
    active_conv = _start_care_team(client, patient_headers, nurse.id).json()

    # Mute the first thread while it is still empty.
    muted = client.patch(
        f"/portal/messages/conversations/{muted_conv['id']}/mute",
        json={"is_muted": True},
        headers=patient_headers,
    )
    assert muted.json()["is_muted"] is True

    # A new message arrives in the *unmuted* thread -> exactly one unread.
    client.post(
        f"/messages/conversations/{active_conv['id']}/messages",
        json={"body": "Unread in the live thread"},
        headers=nurse_headers,
    )
    count = client.get("/portal/messages/unread-count", headers=patient_headers).json()
    assert count["unread_count"] == 1

    # A message in the muted thread still counts toward the total: muting only
    # silences notifications, it never hides the messages themselves.
    client.post(
        f"/messages/conversations/{muted_conv['id']}/messages",
        json={"body": "Unread in the muted thread"},
        headers=doctor_headers,
    )
    count = client.get("/portal/messages/unread-count", headers=patient_headers).json()
    assert count["unread_count"] == 2


def test_mute_toggle(client, portal_setup):
    doctor = portal_setup["doctor"]
    conversation = _start_care_team(client, portal_setup["headers_a"], doctor.id).json()
    url = f"/portal/messages/conversations/{conversation['id']}/mute"

    # No body -> toggle on.
    toggled = client.patch(url, headers=portal_setup["headers_a"])
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["is_muted"] is True

    # Explicit value wins.
    cleared = client.patch(
        url, json={"is_muted": False}, headers=portal_setup["headers_a"]
    )
    assert cleared.json()["is_muted"] is False


# --------------------------------------------------------------------------- #
# Participant-only access
# --------------------------------------------------------------------------- #
def test_other_patient_cannot_read_conversation(client, portal_setup):
    doctor = portal_setup["doctor"]
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Private"
    ).json()
    res = client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_b"],
    )
    assert res.status_code == 403


def test_other_patient_cannot_send(client, portal_setup):
    doctor = portal_setup["doctor"]
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Private"
    ).json()
    res = client.post(
        f"/portal/messages/conversations/{conversation['id']}/messages",
        json={"body": "Intruder"},
        headers=portal_setup["headers_b"],
    )
    assert res.status_code == 403


def test_uninvolved_staff_cannot_read(client, portal_setup, auth_headers):
    """A doctor who is not a participant is refused (the other doctor's thread)."""
    doctor = portal_setup["doctor"]
    conversation = _start_care_team(
        client, portal_setup["headers_a"], doctor.id, message="Private"
    ).json()
    res = client.get(
        f"/messages/conversations/{conversation['id']}", headers=auth_headers
    )
    assert res.status_code == 403


def test_unknown_conversation_is_404(client, portal_setup):
    res = client.get(
        "/portal/messages/conversations/424242",
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 404


# --------------------------------------------------------------------------- #
# Peer Buddy — opt-in gate + anonymity
# --------------------------------------------------------------------------- #
def test_peer_buddy_requires_opt_in(client, portal_setup):
    """Neither patient has joined the community -> 403."""
    res = _start_peer_buddy(client, portal_setup["headers_a"], "GraceNote")
    assert res.status_code == 403


def test_peer_buddy_requires_counterpart_to_be_opted_in(client, portal_setup):
    _opt_in(client, portal_setup["headers_a"], "QuietRiver")
    # The counterpart exists but has not opted in yet.
    client.put(
        "/portal/community/profile",
        json={"display_handle": "GraceNote", "opted_in": False},
        headers=portal_setup["headers_b"],
    )
    res = _start_peer_buddy(client, portal_setup["headers_a"], "GraceNote")
    assert res.status_code == 404


def test_peer_buddy_happy_path_and_anonymity(client, portal_setup):
    _opt_in(client, portal_setup["headers_a"], "QuietRiver", color="rose")
    _opt_in(client, portal_setup["headers_b"], "GraceNote", color="sky")

    res = _start_peer_buddy(
        client, portal_setup["headers_a"], "GraceNote", message="Hi there"
    )
    assert res.status_code == 201, res.text
    conversation = res.json()
    assert conversation["conversation_type"] == "peer_buddy"
    # The counterpart is exposed by handle only.
    assert conversation["counterpart"]["display_name"] == "GraceNote"
    assert conversation["counterpart"]["handle"] == "GraceNote"
    assert conversation["counterpart"]["display_name"] not in {"Bob Brown", "Alice Adams"}

    # Neither side ever leaks a real name, email or MRN.
    thread = client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_a"],
    )
    inbox = client.get(
        "/portal/messages/conversations", headers=portal_setup["headers_a"]
    )
    for response in (res, thread, inbox):
        text = _blob(response)
        for secret in (
            "Alice",
            "Adams",
            "Bob",
            "Brown",
            "MRN-PORTAL-A",
            "MRN-PORTAL-B",
            "portal.alice@test.local",
            "portal.bob@test.local",
        ):
            assert secret not in text, f"leaked {secret!r} in {text}"


def test_peer_buddy_reply_requires_ongoing_opt_in(client, portal_setup):
    """Replying to a peer thread is blocked once the sender opts out."""
    _opt_in(client, portal_setup["headers_a"], "QuietRiver")
    _opt_in(client, portal_setup["headers_b"], "GraceNote")
    conversation = _start_peer_buddy(
        client, portal_setup["headers_a"], "GraceNote", message="Hi"
    ).json()

    # Patient A leaves the community again.
    client.put(
        "/portal/community/profile",
        json={"display_handle": "QuietRiver", "opted_in": False},
        headers=portal_setup["headers_a"],
    )
    res = client.post(
        f"/portal/messages/conversations/{conversation['id']}/messages",
        json={"body": "Still around?"},
        headers=portal_setup["headers_a"],
    )
    assert res.status_code == 403
    # ...but reading history is still allowed.
    assert (
        client.get(
            f"/portal/messages/conversations/{conversation['id']}",
            headers=portal_setup["headers_a"],
        ).status_code
        == 200
    )


def test_peer_buddy_is_viewable_by_the_other_patient(client, portal_setup):
    _opt_in(client, portal_setup["headers_a"], "QuietRiver", color="rose")
    _opt_in(client, portal_setup["headers_b"], "GraceNote", color="sky")
    conversation = _start_peer_buddy(
        client, portal_setup["headers_a"], "GraceNote", message="Hi there"
    ).json()

    thread = client.get(
        f"/portal/messages/conversations/{conversation['id']}",
        headers=portal_setup["headers_b"],
    )
    assert thread.status_code == 200, thread.text
    # Bob sees the counterpart as the other handle.
    assert thread.json()["counterpart"]["display_name"] == "QuietRiver"
    # The original message is not Bob's.
    assert thread.json()["messages"][0]["is_mine"] is False


def test_peer_buddy_never_appears_on_the_staff_desk(client, portal_setup):
    _opt_in(client, portal_setup["headers_a"], "QuietRiver")
    _opt_in(client, portal_setup["headers_b"], "GraceNote")
    _start_peer_buddy(client, portal_setup["headers_a"], "GraceNote", message="Hey")

    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    # Give the doctor a care-team thread too.
    _start_care_team(client, portal_setup["headers_a"], doctor.id, message="Care team")

    rows = client.get("/messages/conversations", headers=staff_headers).json()
    assert all(row["conversation_type"] == "care_team" for row in rows)
    assert len(rows) == 1


def test_staff_cannot_read_peer_buddy_thread(client, portal_setup):
    _opt_in(client, portal_setup["headers_a"], "QuietRiver")
    _opt_in(client, portal_setup["headers_b"], "GraceNote")
    conversation = _start_peer_buddy(
        client, portal_setup["headers_a"], "GraceNote", message="Hey"
    ).json()

    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    res = client.get(
        f"/messages/conversations/{conversation['id']}", headers=staff_headers
    )
    assert res.status_code == 403


# --------------------------------------------------------------------------- #
# Contact pickers
# --------------------------------------------------------------------------- #
def test_staff_contact_list_excludes_patients(client, portal_setup):
    rows = client.get(
        "/portal/messages/staff", headers=portal_setup["headers_a"]
    ).json()
    assert rows, "at least one staff member should be available"
    assert all(row["role"] in {"doctor", "nurse", "admin", "super_admin"} for row in rows)
    assert all(row["role"] != "patient" for row in rows)


def test_staff_contact_directory_requires_auth(client):
    assert client.get("/messages/contacts").status_code == 401


def test_staff_contact_directory_forbidden_for_patient(client, portal_setup):
    assert (
        client.get("/messages/contacts", headers=portal_setup["headers_a"]).status_code
        == 403
    )


def test_staff_contact_directory_lists_messageable_patients(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    rows = client.get("/messages/contacts", headers=staff_headers).json()
    assert {row["display_name"] for row in rows} == {"Alice Adams", "Bob Brown"}
    alice = next(row for row in rows if row["display_name"] == "Alice Adams")
    assert alice["patient_id"] == portal_setup["patient_a"].id
    assert alice["mrn"] == "MRN-PORTAL-A"


def test_peer_contact_list_is_pseudonymous(client, portal_setup):
    _opt_in(client, portal_setup["headers_b"], "GraceNote", color="sky")
    # Patient A has not opted in, but can still browse contacts.
    rows = client.get(
        "/portal/messages/community", headers=portal_setup["headers_a"]
    ).json()
    assert [row["display_handle"] for row in rows] == ["GraceNote"]
    text = json.dumps(rows)
    assert "Bob" not in text and "Brown" not in text and "MRN-PORTAL-B" not in text


# --------------------------------------------------------------------------- #
# Staff-initiated care-team conversation (triage-rail "Message Patient" shortcut)
# --------------------------------------------------------------------------- #
def _staff_start(client, headers, patient_id, message=None):
    payload = {"patient_id": patient_id}
    if message:
        payload["message"] = message
    return client.post("/messages/conversations", json=payload, headers=headers)


def test_staff_starts_a_care_team_conversation(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    patient = portal_setup["patient_a"]

    res = _staff_start(client, staff_headers, patient.id, message="Thinking of you")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["conversation_type"] == "care_team"
    assert body["patient_name"] == "Alice Adams"
    assert body["patient_mrn"] == "MRN-PORTAL-A"

    # The patient now sees the thread and the message in their inbox.
    thread = client.get(
        f"/portal/messages/conversations/{body['id']}", headers=portal_setup["headers_a"]
    )
    assert thread.status_code == 200, thread.text
    assert thread.json()["messages"][-1]["body"] == "Thinking of you"


def test_staff_start_reuses_existing_conversation(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    patient = portal_setup["patient_a"]

    first = _staff_start(client, staff_headers, patient.id).json()
    second = _staff_start(client, staff_headers, patient.id).json()
    assert first["id"] == second["id"]


def test_staff_start_unknown_patient_is_404(client, portal_setup):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    assert _staff_start(client, staff_headers, 999999).status_code == 404


def test_staff_start_rejects_unlinked_patient(client, portal_setup, db_session):
    doctor = portal_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    patient = models.Patient(
        mrn="MRN-NO-LOGIN",
        first_name="No",
        last_name="Login",
        dob=date(1970, 1, 1),
        gender="male",
        phone="+1-555-0000",
        blood_group="O+",
        allergies="None known",
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    assert _staff_start(client, staff_headers, patient.id).status_code == 400


def test_patient_cannot_start_a_staff_conversation(client, portal_setup):
    res = _staff_start(
        client, portal_setup["headers_a"], portal_setup["patient_b"].id
    )
    assert res.status_code == 403

