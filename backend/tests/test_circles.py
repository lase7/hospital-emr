"""Tests for Live Healing Circles (``/portal/circles`` + the live WebSocket).

Covers the auth / role / opt-in gates, the membership gate on reading and
posting, circle metadata (counts, previews, live presence), HTTP -> WebSocket
broadcast fan-out, socket authentication and presence, and the community privacy
contract (no real name / email / MRN / internal id ever leaks).
"""
import json

import pytest
from starlette.websockets import WebSocketDisconnect

import models
from conftest import _make_linked_patient, login_headers
from routers import circles as circles_router


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _opt_in(client, headers, handle, color="brand"):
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


def _token(headers):
    return headers["Authorization"].split(" ", 1)[1]


def _ws_path(circle_id, headers):
    return f"/portal/circles/{circle_id}/ws?token={_token(headers)}"


def _join(client, headers, circle_id):
    return client.post(f"/portal/circles/{circle_id}/join", headers=headers)


def _leave(client, headers, circle_id):
    return client.delete(f"/portal/circles/{circle_id}/join", headers=headers)


def _post(client, headers, circle_id, body):
    return client.post(
        f"/portal/circles/{circle_id}/messages", json={"body": body}, headers=headers
    )


def _messages(client, headers, circle_id):
    return client.get(f"/portal/circles/{circle_id}/messages", headers=headers)


def _list(client, headers):
    return client.get("/portal/circles", headers=headers)


def _blob(response):
    return json.dumps(response.json())


@pytest.fixture(autouse=True)
def _isolate_hub():
    """Keep the in-process presence registry from leaking between tests."""
    circles_router.hub.reset()
    yield
    circles_router.hub.reset()


@pytest.fixture()
def circle_setup(client, db_session, portal_setup):
    """Two opted-in patients (A="QuietRiver", B="GraceNote") + two circles."""
    circle = models.HealingCircle(
        slug="morning-hope",
        name="Morning Hope Circle",
        description="Start the day together.",
        topic="Encouragement",
        icon="Sun",
    )
    other = models.HealingCircle(
        slug="quiet-night",
        name="Quiet Night Circle",
        topic="Companionship",
        icon="Moon",
    )
    db_session.add_all([circle, other])
    db_session.commit()
    db_session.refresh(circle)
    db_session.refresh(other)

    _opt_in(client, portal_setup["headers_a"], "QuietRiver", color="rose")
    _opt_in(client, portal_setup["headers_b"], "GraceNote", color="sky")

    setup = dict(portal_setup)
    setup.update({"circle": circle, "other_circle": other})
    return setup


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_circles_requires_auth(client):
    assert _list(client, {}).status_code == 401


def test_circles_forbidden_for_staff(client, auth_headers):
    """The circle rooms are patient-only; a doctor is refused."""
    assert _list(client, auth_headers).status_code == 403


def test_circles_unlinked_patient_is_404(client, patient_headers):
    assert _list(client, patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Listing + membership
# --------------------------------------------------------------------------- #
def test_list_circles_shows_metadata(client, circle_setup):
    rows = _list(client, circle_setup["headers_a"]).json()
    slugs = {row["slug"] for row in rows}
    assert {"morning-hope", "quiet-night"} <= slugs

    item = next(row for row in rows if row["slug"] == "morning-hope")
    assert item["name"] == "Morning Hope Circle"
    assert item["topic"] == "Encouragement"
    assert item["is_member"] is False
    assert item["member_count"] == 0
    assert item["message_count"] == 0
    assert item["online_count"] == 0
    assert item["last_message_preview"] is None


def test_join_is_idempotent_and_leave_works(client, circle_setup):
    circle_id = circle_setup["circle"].id
    headers = circle_setup["headers_a"]

    joined = _join(client, headers, circle_id)
    assert joined.status_code == 200, joined.text
    assert joined.json()["is_member"] is True
    assert joined.json()["member_count"] == 1

    # Joining again does not double-count.
    again = _join(client, headers, circle_id)
    assert again.json()["member_count"] == 1

    left = _leave(client, headers, circle_id)
    assert left.status_code == 200, left.text
    assert left.json()["is_member"] is False
    assert left.json()["member_count"] == 0

    # Leaving again is a no-op.
    assert _leave(client, headers, circle_id).json()["is_member"] is False


def test_join_requires_opt_in(client, db_session, circle_setup):
    """A patient with no community profile cannot join a live circle."""
    user, _patient = _make_linked_patient(
        db_session, "nomad@test.local", "MRN-NOMAD", "Nomad", "Nix"
    )
    headers = login_headers(client, user.email)
    res = _join(client, headers, circle_setup["circle"].id)
    assert res.status_code == 403
    # ...but the circle list is still browsable.
    assert _list(client, headers).status_code == 200


def test_unknown_circle_is_404(client, circle_setup):
    headers = circle_setup["headers_a"]
    assert client.get("/portal/circles/999999", headers=headers).status_code == 404
    assert _join(client, headers, 999999).status_code == 404
    assert _messages(client, headers, 999999).status_code == 404


# --------------------------------------------------------------------------- #
# Membership gate on reading / posting
# --------------------------------------------------------------------------- #
def test_non_member_cannot_read_or_post(client, circle_setup):
    circle_id = circle_setup["circle"].id
    headers = circle_setup["headers_a"]
    assert _messages(client, headers, circle_id).status_code == 403
    assert _post(client, headers, circle_id, "Let me in").status_code == 403


def test_member_can_post_and_read(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    res = _post(client, a, circle_id, "Good morning, circle!")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["author_handle"] == "QuietRiver"
    assert body["author_avatar_color"] == "rose"
    assert body["is_mine"] is True

    # The other member reads it, correctly flagged as not theirs.
    listing = _messages(client, b, circle_id)
    assert listing.status_code == 200, listing.text
    rows = listing.json()
    assert [row["body"] for row in rows] == ["Good morning, circle!"]
    assert rows[0]["is_mine"] is False
    assert rows[0]["author_handle"] == "QuietRiver"

    # The room summary reflects members / messages / preview.
    item = next(
        row for row in _list(client, a).json() if row["id"] == circle_id
    )
    assert item["member_count"] == 2
    assert item["message_count"] == 1
    assert item["last_message_preview"] == "Good morning, circle!"
    assert item["last_message_at"] is not None


def test_blank_message_is_rejected(client, circle_setup):
    circle_id = circle_setup["circle"].id
    headers = circle_setup["headers_a"]
    _join(client, headers, circle_id)
    assert _post(client, headers, circle_id, "   ").status_code == 422


def test_privacy_contract_never_leaks_identity(client, circle_setup):
    circle_id = circle_setup["circle"].id
    headers = circle_setup["headers_a"]
    _join(client, headers, circle_id)
    _post(client, headers, circle_id, "Hello friends")

    for response in (_list(client, headers), _messages(client, headers, circle_id)):
        text = _blob(response)
        for secret in (
            "Alice",
            "Adams",
            "MRN-PORTAL-A",
            "portal.alice@test.local",
            "author_patient_id",
            "patient_id",
        ):
            assert secret not in text, f"leaked {secret!r} in {text}"


# --------------------------------------------------------------------------- #
# WebSocket: authentication + authorisation (before accept)
# --------------------------------------------------------------------------- #
def test_ws_requires_a_valid_token(client, circle_setup):
    circle_id = circle_setup["circle"].id
    for url in (
        f"/portal/circles/{circle_id}/ws",
        f"/portal/circles/{circle_id}/ws?token=not-a-real-token",
    ):
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect(url):
                pass
        assert excinfo.value.code == 4401


def test_ws_rejects_non_member(client, circle_setup):
    circle_id = circle_setup["circle"].id
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_path(circle_id, circle_setup["headers_a"])):
            pass
    assert excinfo.value.code == 4403


def test_ws_rejects_non_opted_in_patient(client, db_session, circle_setup):
    circle_id = circle_setup["circle"].id
    user, _patient = _make_linked_patient(
        db_session, "moss@test.local", "MRN-MOSS", "Gray", "Moss"
    )
    headers = login_headers(client, user.email)
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_path(circle_id, headers)):
            pass
    assert excinfo.value.code == 4403


def test_ws_rejects_unknown_circle(client, circle_setup):
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_path(999999, circle_setup["headers_a"])):
            pass
    assert excinfo.value.code == 4404


# --------------------------------------------------------------------------- #
# WebSocket: live room behaviour
# --------------------------------------------------------------------------- #
def test_ws_ready_and_presence(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        ready_a = ws_a.receive_json()
        assert ready_a["type"] == "ready"
        assert ready_a["handle"] == "QuietRiver"
        assert ready_a["avatar_color"] == "rose"
        assert ready_a["online_count"] == 1

        with client.websocket_connect(_ws_path(circle_id, b)) as ws_b:
            ready_b = ws_b.receive_json()
            assert ready_b["type"] == "ready"
            assert ready_b["handle"] == "GraceNote"
            assert ready_b["online_count"] == 2

            # The member already in the room is told the count went up.
            presence = ws_a.receive_json()
            assert presence["type"] == "presence"
            assert presence["online_count"] == 2


def test_ws_online_count_reflected_in_rest_list(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a = circle_setup["headers_a"]
    _join(client, a, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        ws_a.receive_json()  # ready
        item = next(
            row for row in _list(client, a).json() if row["id"] == circle_id
        )
        assert item["online_count"] == 1


def test_ws_message_roundtrip(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        assert ws_a.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_path(circle_id, b)) as ws_b:
            assert ws_b.receive_json()["type"] == "ready"
            assert ws_a.receive_json()["online_count"] == 2  # presence

            ws_b.send_json({"type": "message", "body": "Hello from Grace"})

            event_a = ws_a.receive_json()
            assert event_a["type"] == "message"
            assert event_a["circle_id"] == circle_id
            assert event_a["message"]["body"] == "Hello from Grace"
            assert event_a["message"]["author_handle"] == "GraceNote"
            assert event_a["message"]["author_avatar_color"] == "sky"

            # The sender receives the confirmed (echoed) message too.
            event_b = ws_b.receive_json()
            assert event_b["type"] == "message"
            assert event_b["message"]["author_handle"] == "GraceNote"

    # ...and the message is persisted for late joiners / REST readers.
    listing = _messages(client, a, circle_id).json()
    assert [row["body"] for row in listing] == ["Hello from Grace"]


def test_rest_post_broadcasts_to_connected_member(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        assert ws_a.receive_json()["type"] == "ready"

        # B posts over plain HTTP while A sits in the live room.
        res = _post(client, b, circle_id, "Posted over HTTP")
        assert res.status_code == 201, res.text

        event = ws_a.receive_json()
        assert event["type"] == "message"
        assert event["message"]["body"] == "Posted over HTTP"
        assert event["message"]["author_handle"] == "GraceNote"


def test_ws_typing_is_relayed_to_others(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        assert ws_a.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_path(circle_id, b)) as ws_b:
            assert ws_b.receive_json()["type"] == "ready"
            assert ws_a.receive_json()["online_count"] == 2  # presence

            ws_b.send_json({"type": "typing"})
            event = ws_a.receive_json()
            assert event["type"] == "typing"
            assert event["handle"] == "GraceNote"
            assert event["avatar_color"] == "sky"


def test_ws_disconnect_updates_presence(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        assert ws_a.receive_json()["online_count"] == 1  # ready
        with client.websocket_connect(_ws_path(circle_id, b)) as ws_b:
            assert ws_b.receive_json()["online_count"] == 2  # ready
            assert ws_a.receive_json()["online_count"] == 2  # presence (join)

        # B has closed; A is told the room shrank back to one.
        leave = ws_a.receive_json()
        assert leave["type"] == "presence"
        assert leave["online_count"] == 1


def test_ws_ignores_malformed_and_blank_frames(client, circle_setup):
    circle_id = circle_setup["circle"].id
    a, b = circle_setup["headers_a"], circle_setup["headers_b"]
    _join(client, a, circle_id)
    _join(client, b, circle_id)

    with client.websocket_connect(_ws_path(circle_id, a)) as ws_a:
        assert ws_a.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_path(circle_id, b)) as ws_b:
            assert ws_b.receive_json()["type"] == "ready"
            assert ws_a.receive_json()["online_count"] == 2  # presence

            # Malformed JSON and a blank body are both ignored; the next real
            # message still round-trips cleanly.
            ws_b.send_text("this is not json")
            ws_b.send_json({"type": "message", "body": "   "})
            ws_b.send_json({"type": "message", "body": "Real message"})

            event = ws_a.receive_json()
            assert event["message"]["body"] == "Real message"

    listing = _messages(client, a, circle_id).json()
    assert [row["body"] for row in listing] == ["Real message"]
