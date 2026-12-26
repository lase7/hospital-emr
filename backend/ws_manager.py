"""In-process WebSocket fan-out for the live messaging inbox.

This module hosts the single, dependency-free :class:`ConnectionManager` used
by the ``/ws/messages`` socket. It deliberately avoids Redis or any third-party
socket library: the whole app runs on one uvicorn event loop, so a plain
``user_id -> set[WebSocket]`` map is enough to route private events.

Why an outbox queue instead of awaiting ``websocket.send_json`` directly?

The endpoints that fan a freshly-stored message out to its recipient are plain
``def`` handlers — FastAPI runs them in a worker thread, so they cannot
``await``. Each live connection therefore owns a small ``asyncio.Queue`` outbox
that a per-connection *pump* coroutine drains onto the wire. ``send_to_user``
only enqueues (handing the enqueue back to the socket's loop when called from a
worker thread), which keeps the sync REST handlers and the async socket handlers
on the same code path.
"""
from __future__ import annotations

import asyncio
import threading
from typing import Dict, Iterable, Set

from fastapi import WebSocket
from starlette.websockets import WebSocketState


class _Delivered:
    """A cheap awaitable no-op returned by :meth:`ConnectionManager.send_to_user`.

    The payload has already been queued by the time this object is produced, so
    the helper can be used either fire-and-forget::

        manager.send_to_user(user_id, payload)

    or awaited, for symmetry with an async call site::

        await manager.send_to_user(user_id, payload)

    Awaiting it never suspends — it exists purely so both spellings work.
    """

    __slots__ = ()

    def __await__(self):
        return iter(())


_DELIVERED = _Delivered()


class ConnectionManager:
    """Maps ``user_id -> set[WebSocket]`` and fans payloads out to every tab.

    A single user may hold several sockets open at once (multiple tabs or
    devices), so each user id maps to a *set* of connections. Every helper is
    safe to call with an unknown user or an already-closed socket: closed
    sockets are pruned rather than raising.

    The REST message endpoints are plain ``def`` handlers, so FastAPI runs them
    in a worker thread where they cannot ``await``. Each socket therefore keeps
    a small ``asyncio.Queue`` outbox. ``send_to_user`` only enqueues (using
    ``call_soon_threadsafe`` when called off the socket's loop), and a
    per-connection pump coroutine drains the outbox onto the wire.
    """

    def __init__(self) -> None:
        # user_id -> set of live sockets. A user may have several tabs/devices.
        self._connections: Dict[int, Set[WebSocket]] = {}
        # Per-socket outbox + the event loop it belongs to.
        self._outboxes: Dict[WebSocket, "asyncio.Queue"] = {}
        self._loops: Dict[WebSocket, asyncio.AbstractEventLoop] = {}
        # Serialises writes so a pong and an async fan-out never race.
        self._send_locks: Dict[WebSocket, asyncio.Lock] = {}
        # REST handlers and socket handlers may touch the maps concurrently.
        self._lock = threading.RLock()

    def connect(self, user_id: int, websocket: WebSocket) -> "asyncio.Queue":
        """Register ``websocket`` for ``user_id`` and return its outbox queue."""
        queue: "asyncio.Queue" = asyncio.Queue()
        loop = asyncio.get_running_loop()
        with self._lock:
            self._connections.setdefault(user_id, set()).add(websocket)
            self._outboxes[websocket] = queue
            self._loops[websocket] = loop
            self._send_locks[websocket] = asyncio.Lock()
        return queue

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        """Forget a connection, dropping the user bucket once it is empty."""
        with self._lock:
            room = self._connections.get(user_id)
            if room is not None:
                room.discard(websocket)
                if not room:
                    self._connections.pop(user_id, None)
            self._outboxes.pop(websocket, None)
            self._loops.pop(websocket, None)
            self._send_locks.pop(websocket, None)

    def send_to_user(self, user_id: int, payload: dict) -> "_Delivered":
        """Queue ``payload`` for every open socket belonging to ``user_id``.

        Returns an awaitable no-op (see :class:`_Delivered`) so callers may
        either ignore the result or ``await`` it.
        """
        with self._lock:
            sockets = list(self._connections.get(user_id, ()))
            for websocket in sockets:
                # Prune sockets that have already gone away instead of erroring.
                if not self._is_open(websocket):
                    self.disconnect(user_id, websocket)
                    continue
                queue = self._outboxes.get(websocket)
                loop = self._loops.get(websocket)
                if queue is None or loop is None:
                    continue
                try:
                    running = asyncio.get_running_loop()
                except RuntimeError:
                    running = None
                try:
                    if running is loop:
                        queue.put_nowait(payload)
                    elif loop.is_closed():
                        self.disconnect(user_id, websocket)
                    else:
                        # We are on a worker thread (sync REST handler): hand
                        # the enqueue back to the socket's own event loop.
                        loop.call_soon_threadsafe(queue.put_nowait, payload)
                except RuntimeError:
                    # The loop went away between the check and the call.
                    self.disconnect(user_id, websocket)
        return _DELIVERED

    def broadcast(self, user_ids: Iterable[int], payload: dict) -> None:
        """Send ``payload`` to several users (e.g. every chat participant)."""
        for user_id in user_ids:
            self.send_to_user(user_id, payload)

    def send_lock(self, websocket: WebSocket) -> asyncio.Lock:
        """The write lock shared by the pump and the inbound ping responder."""
        with self._lock:
            lock = self._send_locks.get(websocket)
            if lock is None:
                lock = asyncio.Lock()
                self._send_locks[websocket] = lock
            return lock

    def online(self, user_id: int) -> int:
        """How many sockets ``user_id`` currently holds open."""
        with self._lock:
            return len(self._connections.get(user_id, ()))

    def reset(self) -> None:
        """Drop every connection (used by tests / a fresh process)."""
        with self._lock:
            self._connections.clear()
            self._outboxes.clear()
            self._loops.clear()
            self._send_locks.clear()

    @staticmethod
    def _is_open(websocket: WebSocket) -> bool:
        return websocket.client_state == WebSocketState.CONNECTED

    # ------------------------------------------------------------------ #
    # Backwards-compatible aliases for the earlier ``register``/``unregister``
    # spelling used by callers before this module was extracted.
    # ------------------------------------------------------------------ #
    register = connect
    unregister = disconnect


# One process-wide registry; the app runs a single uvicorn event loop.
manager = ConnectionManager()
