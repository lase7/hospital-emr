"""Tests for Stage 5 safe messaging: peer blocking + the live ``/ws/messages``.

Covers the peer-block management endpoints (auth/role gates, idempotency,
mutual enforcement on starting *and* continuing a peer-buddy chat, the contact
picker, and the pseudonymity contract) and the real-time private inbox socket
(authentication, the ``ready`` handshake, REST -> socket fan-out, socket sends,
typing relays, malformed frames and the block guard on the socket path).
"""
import json

import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import _make_linked_patient, login_headers
from routers import messaging as messaging_router

BLOCK_PATHS = [
    ("get", "/portal/messages/blocks"),
    ("post", "/portal/messages/blocks"),
    ("delete", "/portal/messages/blocks/GraceNote"),
]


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


def _start_peer_buddy(client, headers, handle, message=None):
    payload = {"conversation_type": "peer_buddy", "peer_handle": handle}
    if message:
        payload["message"] = message
    return client.post("/portal/messages/conversations", json=payload, headers=headers)


def _start_care_team(client, headers, staff_user_id, message=None):
    payload = {"conversation_type": "care_team", "staff_user_id": staff_user_id}
    if message:
        payload["message"] = message
    return client.post("/portal/messages/conversations", json=payload, headers=headers)


def _send(client, headers, conversation_id, body):
    return client.post(
        f"/portal/messages/conversations/{conversation_id}/messages",
        json={"body": body},
        headers=headers,
    )


def _block(client, headers, handle, reason=None):
    payload = {"handle": handle}
    if reason:
        payload["reason"] = reason
    return client.post("/portal/messages/blocks", json=payload, headers=headers)


def _unblock(client, headers, handle):
    return client.delete(
        f"/portal/messages/blocks/{handle}", headers=headers
    )


def _token(headers):
    return headers["Authorization"].split(" ", 1)[1]


def _ws_url(headers):
    return f"/ws/messages?token={_token(headers)}"


def _blob(response):
    return json.dumps(response.json())


@pytest.fixture(autouse=True)
def _isolate_hub():
    """Keep the in-process socket registry from leaking between tests."""
    messaging_router.hub.reset()
    yield
    messaging_router.hub.reset()


@pytest.fixture()
def peer_setup(client, db_session, portal_setup):
    """Two opted-in peers (A="QuietRiver", B="GraceNote") + a third ("ThirdPeer")."""
    _opt_in(client, portal_setup["headers_a"], "QuietRiver", color="rose")
    _opt_in(client, portal_setup["headers_b"], "GraceNote", color="sky")

    user_c, _patient_c = _make_linked_patient(
        db_session, "portal.cara@test.local", "MRN-PORTAL-C", "Cara", "Cruz"
    )
    headers_c = login_headers(client, user_c.email)
    _opt_in(client, headers_c, "ThirdPeer", color="teal")

    setup = dict(portal_setup)
    setup["headers_c"] = headers_c
    return setup


# --------------------------------------------------------------------------- #
# Peer blocking — auth + role gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("method,path", BLOCK_PATHS)
def test_block_endpoints_require_auth(client, method, path):
    res = getattr(client, method)(path)
    assert res.status_code == 401


def test_block_endpoints_forbidden_for_staff(client, auth_headers):
    assert client.get("/portal/messages/blocks", headers=auth_headers).status_code == 403
    res = _block(client, auth_headers, "GraceNote")
    assert res.status_code == 403


# --------------------------------------------------------------------------- #
# Peer blocking — happy path
# --------------------------------------------------------------------------- #
def test_block_list_starts_empty(client, peer_setup):
    res = client.get("/portal/messages/blocks", headers=peer_setup["headers_a"])
    assert res.status_code == 200, res.text
    assert res.json() == []


def test_block_unknown_handle_is_404(client, peer_setup):
    assert _block(client, peer_setup["headers_a"], "NoSuchPeer").status_code == 404
    assert _unblock(client, peer_setup["headers_a"], "NoSuchPeer").status_code == 404


def test_cannot_block_yourself(client, peer_setup):
    res = _block(client, peer_setup["headers_a"], "QuietRiver")
    assert res.status_code == 400


def test_block_list_unblock_roundtrip(client, peer_setup):
    headers = peer_setup["headers_a"]

    created = _block(client, headers, "GraceNote", reason="Kept asking for my number")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["display_handle"] == "GraceNote"
    assert body["avatar_color"] == "sky"
    assert body["reason"] == "Kept asking for my number"

    listed = client.get("/portal/messages/blocks", headers=headers).json()
    assert [row["display_handle"] for row in listed] == ["GraceNote"]

    # Blocking again is idempotent (no duplicate, no 500).
    again = _block(client, headers, "GraceNote")
    assert again.status_code == 201
    assert len(client.get("/portal/messages/blocks", headers=headers).json()) == 1

    removed = _unblock(client, headers, "GraceNote")
    assert removed.status_code == 200, removed.text
    assert removed.json()["status"] == "unblocked"
    assert client.get("/portal/messages/blocks", headers=headers).json() == []

    # Unblocking again is a harmless no-op.
    assert _unblock(client, headers, "GraceNote").status_code == 200


def test_block_list_never_leaks_identity(client, peer_setup):
    headers = peer_setup["headers_a"]
    _block(client, headers, "GraceNote", reason="Enough")
    text = _blob(client.get("/portal/messages/blocks", headers=headers))
    for secret in ("Bob", "Brown", "MRN-PORTAL-B", "portal.bob@test.local", "patient_id"):
        assert secret not in text, f"leaked {secret!r} in {text}"


# --------------------------------------------------------------------------- #
# Peer blocking — enforcement
# --------------------------------------------------------------------------- #
def test_block_hides_peer_from_contact_list_both_directions(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]

    # Before the block, A can see both other peers.
    before = client.get("/portal/messages/community", headers=a).json()
    assert {row["display_handle"] for row in before} == {"GraceNote", "ThirdPeer"}

    _block(client, a, "GraceNote")

    # A no longer sees the blocked peer...
    after_a = client.get("/portal/messages/community", headers=a).json()
    assert {row["display_handle"] for row in after_a} == {"ThirdPeer"}
    # ...and the blocked peer no longer sees A (mutual enforcement).
    after_b = client.get("/portal/messages/community", headers=b).json()
    assert "QuietRiver" not in {row["display_handle"] for row in after_b}


def test_blocked_peer_cannot_start_a_conversation(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    _block(client, a, "GraceNote")

    # The blocker cannot open a chat with the blocked peer.
    assert _start_peer_buddy(client, a, "GraceNote", "hello?").status_code == 403
    # ...and the blocked peer cannot open one with the blocker either.
    assert _start_peer_buddy(client, b, "QuietRiver", "hello?").status_code == 403


def test_block_stops_an_existing_thread_but_keeps_history(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    conversation = _start_peer_buddy(client, a, "GraceNote", message="Hi there").json()
    cid = conversation["id"]

    _block(client, a, "GraceNote")

    # Both sides are refused new messages...
    assert _send(client, a, cid, "one more").status_code == 403
    assert _send(client, b, cid, "leave me alone").status_code == 403
    # ...but the earlier history is still readable by both participants.
    for headers in (a, b):
        thread = client.get(f"/portal/messages/conversations/{cid}", headers=headers)
        assert thread.status_code == 200, thread.text
        assert [m["body"] for m in thread.json()["messages"]] == ["Hi there"]


def test_unblock_restores_messaging(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    conversation = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()
    cid = conversation["id"]

    _block(client, a, "GraceNote")
    assert _send(client, b, cid, "blocked").status_code == 403

    _unblock(client, a, "GraceNote")
    assert _send(client, b, cid, "welcome back").status_code == 201
    assert _start_peer_buddy(client, a, "GraceNote").status_code == 201


def test_block_does_not_affect_care_team(client, peer_setup):
    """Blocking a peer must never interrupt a patient's care-team thread."""
    doctor = peer_setup["doctor"]
    headers = peer_setup["headers_a"]
    conversation = _start_care_team(client, headers, doctor.id, message="Hi doctor").json()

    _block(client, headers, "GraceNote")

    assert _send(client, headers, conversation["id"], "still here").status_code == 201


# --------------------------------------------------------------------------- #
# WebSocket — authentication + authorisation (before accept)
# --------------------------------------------------------------------------- #
def test_ws_requires_a_valid_token(client, peer_setup):
    for url in ("/ws/messages", "/ws/messages?token=not-a-real-token"):
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect(url):
                pass
        assert excinfo.value.code == 1008


def test_ws_allows_every_staff_role(client, storekeeper_headers):
    """Every staff role may hold the live inbox socket open."""
    with client.websocket_connect(_ws_url(storekeeper_headers)) as ws:
        assert ws.receive_json()["type"] == "ready"


def test_ws_rejects_unlinked_patient(client, patient_headers):
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_url(patient_headers)):
            pass
    assert excinfo.value.code == 1008


# --------------------------------------------------------------------------- #
# WebSocket — the live inbox
# --------------------------------------------------------------------------- #
def test_ws_ready_lists_the_users_conversations(client, peer_setup):
    doctor = peer_setup["doctor"]
    headers = peer_setup["headers_a"]
    peer = _start_peer_buddy(client, headers, "GraceNote", message="Hi").json()
    care = _start_care_team(client, headers, doctor.id, message="Hi doctor").json()

    with client.websocket_connect(_ws_url(headers)) as ws:
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert set(ready["conversation_ids"]) == {peer["id"], care["id"]}


def test_ws_receives_a_message_sent_over_rest(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws:
        assert ws.receive_json()["type"] == "ready"

        # B replies over plain HTTP while A sits on the live socket.
        assert _send(client, b, cid, "Posted over HTTP").status_code == 201

        event = ws.receive_json()
        assert event["type"] == "new_message"
        assert event["conversation_id"] == cid
        assert event["message"]["body"] == "Posted over HTTP"
        assert event["message"]["is_mine"] is False
        assert event["message"]["sender_handle"] == "GraceNote"
        assert event["message"]["sender_avatar_color"] == "sky"


def test_ws_send_persists_and_broadcasts_to_both(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws_a:
        assert ws_a.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_url(b)) as ws_b:
            assert ws_b.receive_json()["type"] == "ready"

            ws_a.send_json(
                {"type": "message", "conversation_id": cid, "body": "Live from A"}
            )

            # The sender gets the confirmed (echoed) copy, flagged as theirs.
            echo = ws_a.receive_json()
            assert echo["type"] == "new_message"
            assert echo["message"]["body"] == "Live from A"
            assert echo["message"]["is_mine"] is True
            assert echo["message"]["sender_handle"] == "QuietRiver"

            # The counterpart receives it, flagged as not theirs.
            incoming = ws_b.receive_json()
            assert incoming["message"]["body"] == "Live from A"
            assert incoming["message"]["is_mine"] is False
            assert incoming["message"]["sender_handle"] == "QuietRiver"

    # ...and it is persisted for late joiners / REST readers.
    thread = client.get(
        f"/portal/messages/conversations/{cid}", headers=a
    ).json()
    assert [m["body"] for m in thread["messages"]] == ["Hi", "Live from A"]


def test_ws_typing_is_relayed_to_the_counterpart(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws_a:
        assert ws_a.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_url(b)) as ws_b:
            assert ws_b.receive_json()["type"] == "ready"

            ws_b.send_json({"type": "typing", "conversation_id": cid})
            event = ws_a.receive_json()
            assert event["type"] == "typing"
            assert event["conversation_id"] == cid
            assert event["sender_handle"] == "GraceNote"
            assert event["sender_avatar_color"] == "sky"


def test_ws_ignores_frames_for_unknown_conversations(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws:
        assert ws.receive_json()["type"] == "ready"

        # A message for a conversation A is not part of, plus malformed frames,
        # are all dropped; the next valid frame still round-trips cleanly.
        ws.send_json({"type": "message", "conversation_id": 999999, "body": "nope"})
        ws.send_text("this is not json")
        ws.send_json({"type": "message", "conversation_id": cid, "body": "   "})
        ws.send_json({"type": "message", "conversation_id": cid, "body": "Real one"})

        event = ws.receive_json()
        assert event["message"]["body"] == "Real one"

    thread = client.get(f"/portal/messages/conversations/{cid}", headers=a).json()
    assert [m["body"] for m in thread["messages"]] == ["Hi", "Real one"]


def test_ws_send_is_refused_while_a_block_stands(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]
    _block(client, a, "GraceNote")

    with client.websocket_connect(_ws_url(a)) as ws:
        assert ws.receive_json()["type"] == "ready"

        # A frame sent while blocked is silently dropped...
        ws.send_json({"type": "message", "conversation_id": cid, "body": "blocked!"})

        # ...lifting the block lets the very next frame through, which proves
        # the dropped frame never became a delivered event.
        _unblock(client, a, "GraceNote")
        ws.send_json({"type": "message", "conversation_id": cid, "body": "after"})

        event = ws.receive_json()
        assert event["message"]["body"] == "after"

    thread = client.get(f"/portal/messages/conversations/{cid}", headers=a).json()
    assert [m["body"] for m in thread["messages"]] == ["Hi", "after"]


def test_staff_socket_receives_patient_message(client, peer_setup):
    doctor = peer_setup["doctor"]
    staff_headers = login_headers(client, doctor.email)
    headers = peer_setup["headers_a"]
    cid = _start_care_team(client, headers, doctor.id, message="Hi doctor").json()["id"]

    with client.websocket_connect(_ws_url(staff_headers)) as ws:
        assert ws.receive_json()["type"] == "ready"

        _send(client, headers, cid, "Quick follow-up question")

        event = ws.receive_json()
        assert event["type"] == "new_message"
        assert event["message"]["body"] == "Quick follow-up question"
        assert event["message"]["is_mine"] is False
        # Care-team threads expose the patient's real name to staff.
        assert event["message"]["sender_name"] == "Alice Adams"



# --------------------------------------------------------------------------- #
# WebSocket — the Stage 5 event contract (``new_message`` / ``messages_read``)
# --------------------------------------------------------------------------- #
def test_ws_new_message_event_uses_thread_id(client, peer_setup):
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws:
        assert ws.receive_json()["type"] == "ready"

        assert _send(client, b, cid, "Anybody there?").status_code == 201

        event = ws.receive_json()
        assert event["type"] == "new_message"
        # Both spellings of the thread id are present for the frontend.
        assert event["thread_id"] == cid
        assert event["conversation_id"] == cid
        assert event["message"]["body"] == "Anybody there?"
        assert event["message"]["is_mine"] is False


def test_ws_messages_read_event_when_thread_opened(client, peer_setup):
    a = peer_setup["headers_a"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws:
        assert ws.receive_json()["type"] == "ready"

        # Opening the thread over REST stamps ``last_read_at`` and pushes a
        # ``messages_read`` event so every open tab clears its badge.
        client.get(f"/portal/messages/conversations/{cid}", headers=a)

        event = ws.receive_json()
        assert event["type"] == "messages_read"
        assert event["thread_id"] == cid
        assert event["conversation_id"] == cid


def test_ws_ping_pong_heartbeat(client, peer_setup):
    """A raw ``ping`` text frame is answered with ``pong`` (keeps proxies open)."""
    a = peer_setup["headers_a"]
    with client.websocket_connect(_ws_url(a)) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_text("ping")
        assert ws.receive_text() == "pong"
        # Still usable afterwards: unknown frames are dropped, then a second
        # heartbeat still round-trips.
        ws.send_json({"type": "typing", "conversation_id": 999999})
        ws.send_text("ping")
        assert ws.receive_text() == "pong"



def test_ws_fans_out_to_every_tab_of_the_same_user(client, peer_setup):
    """A message reaches *each* socket a user has open (tabs / devices)."""
    a, b = peer_setup["headers_a"], peer_setup["headers_b"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws_one:
        assert ws_one.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_url(a)) as ws_two:
            assert ws_two.receive_json()["type"] == "ready"

            assert _send(client, b, cid, "Two devices").status_code == 201

            for ws in (ws_one, ws_two):
                event = ws.receive_json()
                assert event["type"] == "new_message"
                assert event["message"]["body"] == "Two devices"


def test_ws_messages_read_reaches_every_tab(client, peer_setup):
    """Opening a thread clears the badge on every socket the user has open."""
    a = peer_setup["headers_a"]
    cid = _start_peer_buddy(client, a, "GraceNote", message="Hi").json()["id"]

    with client.websocket_connect(_ws_url(a)) as ws_one:
        assert ws_one.receive_json()["type"] == "ready"
        with client.websocket_connect(_ws_url(a)) as ws_two:
            assert ws_two.receive_json()["type"] == "ready"

            client.get(f"/portal/messages/conversations/{cid}", headers=a)

            for ws in (ws_one, ws_two):
                event = ws.receive_json()
                assert event["type"] == "messages_read"
                assert event["thread_id"] == cid
