"""Unit tests for the shared real-time WebSocket connection manager."""
import asyncio

from starlette.websockets import WebSocketState

from ws_manager import ConnectionManager


class FakeSocket:
    """Minimal stand-in for a Starlette WebSocket (only ``client_state``)."""

    def __init__(self, state=WebSocketState.CONNECTED):
        self.client_state = state


def test_send_to_user_queues_to_every_open_socket():
    async def scenario():
        manager = ConnectionManager()
        ws_a, ws_b = FakeSocket(), FakeSocket()
        q_a = manager.connect(1, ws_a)
        q_b = manager.connect(1, ws_b)

        assert manager.online(1) == 2

        manager.send_to_user(1, {"type": "new_message", "thread_id": 5})

        assert q_a.get_nowait() == {"type": "new_message", "thread_id": 5}
        assert q_b.get_nowait() == {"type": "new_message", "thread_id": 5}

    asyncio.run(scenario())


def test_closed_sockets_are_pruned_safely():
    async def scenario():
        manager = ConnectionManager()
        ws = FakeSocket()
        manager.connect(7, ws)
        assert manager.online(7) == 1

        # A dead socket is dropped rather than queued to.
        ws.client_state = WebSocketState.DISCONNECTED
        manager.send_to_user(7, {"type": "messages_read"})
        assert manager.online(7) == 0

    asyncio.run(scenario())


def test_disconnect_is_idempotent_and_isolates_users():
    async def scenario():
        manager = ConnectionManager()
        a, b = FakeSocket(), FakeSocket()
        manager.connect(1, a)
        q_b = manager.connect(2, b)

        manager.disconnect(1, a)
        manager.disconnect(1, a)  # harmless double-disconnect
        assert manager.online(1) == 0
        assert manager.online(2) == 1

        manager.send_to_user(2, {"type": "new_message"})
        assert q_b.get_nowait() == {"type": "new_message"}

    asyncio.run(scenario())


def test_reset_drops_every_connection():
    async def scenario():
        manager = ConnectionManager()
        manager.connect(1, FakeSocket())
        manager.connect(2, FakeSocket())
        manager.reset()
        assert manager.online(1) == 0
        assert manager.online(2) == 0

    asyncio.run(scenario())
