"""Live Healing Circles — real-time pseudonymous group support (Stage 4).

One HTTP router (``/portal/circles``) plus a single WebSocket endpoint serve the
real-time peer-support rooms:

* The REST routes list the circles (with member / message counts and live
  presence), let an opted-in patient join or leave, and read or post the message
  history. Posting over REST is fanned out to every connected member, so the two
  transports stay in sync.
* ``WS /portal/circles/{circle_id}/ws?token=...`` is the live room. The bearer
  token travels as a query parameter (browsers cannot set headers on a
  WebSocket). Connecting requires an opted-in member; messages sent over the
  socket are persisted and broadcast to the whole room, and presence is
  announced as members come and go.

Privacy & access contract (enforced here, not just in the UI):

* A patient must have an opted-in ``CommunityProfile`` to join a circle, and must
  be a member to read or post in it (``403`` otherwise); an unknown or inactive
  circle is ``404``.
* Only a patient's ``display_handle`` / ``avatar_color`` ever appear — never a
  real name, email, MRN or internal ``patient_id``.
"""
import asyncio
import contextlib
import json
from typing import Dict, List, Optional, Tuple

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    WebSocketException,
    status,
)
from sqlalchemy import func
from sqlalchemy.orm import Session

import audit
import schemas
from auth import SUPER_ADMIN_ROLES, decode_access_token, require_patient, require_roles
from database import get_db
from models import (
    CircleMembership,
    CircleMessage,
    CommunityProfile,
    HealingCircle,
    Patient,
    User,
    utcnow,
)
from routers.portal import _linked_patient

portal_router = APIRouter(prefix="/portal/circles", tags=["circles"])
# Staff moderation surface (super-admin/admin only).
staff_router = APIRouter(prefix="/circles", tags=["circles"])
_staff_guard = require_roles(*SUPER_ADMIN_ROLES)

PREVIEW_LENGTH = 80
_ANONYMOUS_HANDLE = "Anonymous"
_DEFAULT_AVATAR = "brand"
# Custom WebSocket close codes (4000-4999 are reserved for applications).
_WS_UNAUTHORIZED = 4401
_WS_FORBIDDEN = 4403
_WS_NOT_FOUND = 4404

_OPT_IN_REQUIRED = (
    "Join the community first — choose a display handle and accept the "
    "community guidelines before entering a live circle."
)
_MEMBERSHIP_REQUIRED = "Join this circle to take part."


# --------------------------------------------------------------------------- #
# In-process real-time hub
#
# Every connected socket in a room owns an outbox queue. Because all socket
# handling runs on the single uvicorn event loop, the dict mutations below are
# atomic (they never await), so no lock is needed.
# --------------------------------------------------------------------------- #
class CircleHub:
    """Tracks the live connections per circle and fans out room events."""

    def __init__(self) -> None:
        self._rooms: Dict[int, Dict[WebSocket, "asyncio.Queue[dict]"]] = {}

    def register(self, circle_id: int, websocket: WebSocket) -> "asyncio.Queue[dict]":
        """Add a connection to a room and return its outbox queue."""
        queue: "asyncio.Queue[dict]" = asyncio.Queue()
        self._rooms.setdefault(circle_id, {})[websocket] = queue
        return queue

    def unregister(self, circle_id: int, websocket: WebSocket) -> None:
        """Remove a connection from a room (dropping an empty room)."""
        room = self._rooms.get(circle_id)
        if not room:
            return
        room.pop(websocket, None)
        if not room:
            self._rooms.pop(circle_id, None)

    def online(self, circle_id: int) -> int:
        """How many members are currently connected to a room."""
        return len(self._rooms.get(circle_id, {}))

    def broadcast(self, circle_id: int, payload: dict, exclude: Optional[WebSocket] = None) -> None:
        """Queue ``payload`` for every connection in a room."""
        for websocket, queue in list(self._rooms.get(circle_id, {}).items()):
            if websocket is exclude:
                continue
            queue.put_nowait(payload)

    def reset(self) -> None:
        """Drop every room (used by tests / a fresh process)."""
        self._rooms.clear()


hub = CircleHub()


# --------------------------------------------------------------------------- #
# Lookups & guards
# --------------------------------------------------------------------------- #
def _profile_for(db: Session, patient_id: int) -> Optional[CommunityProfile]:
    return (
        db.query(CommunityProfile)
        .filter(CommunityProfile.patient_id == patient_id)
        .first()
    )


def _require_profile(db: Session, patient: Patient) -> CommunityProfile:
    """Circle access is gated on an opted-in community profile."""
    profile = _profile_for(db, patient.id)
    if profile is None or not profile.opted_in:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=_OPT_IN_REQUIRED
        )
    return profile


def _get_circle_or_404(db: Session, circle_id: int) -> HealingCircle:
    circle = db.get(HealingCircle, circle_id)
    if circle is None or not circle.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Circle not found"
        )
    return circle


def _membership(
    db: Session, circle_id: int, patient_id: int
) -> Optional[CircleMembership]:
    return (
        db.query(CircleMembership)
        .filter(
            CircleMembership.circle_id == circle_id,
            CircleMembership.patient_id == patient_id,
        )
        .first()
    )


def _require_member(
    db: Session, circle: HealingCircle, patient: Patient
) -> CircleMembership:
    membership = _membership(db, circle.id, patient.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=_MEMBERSHIP_REQUIRED
        )
    return membership


# --------------------------------------------------------------------------- #
# Serialisation helpers
# --------------------------------------------------------------------------- #
def _preview(body: str) -> str:
    text = (body or "").strip().replace("\n", " ")
    if len(text) <= PREVIEW_LENGTH:
        return text
    return text[: PREVIEW_LENGTH - 1].rstrip() + "\u2026"


def _identity(profile: Optional[CommunityProfile]) -> Tuple[str, str]:
    """The only two fields a member is ever identified by."""
    if profile is None:
        return _ANONYMOUS_HANDLE, _DEFAULT_AVATAR
    return profile.display_handle or _ANONYMOUS_HANDLE, profile.avatar_color or _DEFAULT_AVATAR


def _profiles_for(
    db: Session, patient_ids: List[int]
) -> Dict[int, CommunityProfile]:
    if not patient_ids:
        return {}
    rows = (
        db.query(CommunityProfile)
        .filter(CommunityProfile.patient_id.in_(set(patient_ids)))
        .all()
    )
    return {profile.patient_id: profile for profile in rows}


def _last_messages(
    db: Session, circle_ids: List[int]
) -> Dict[int, CircleMessage]:
    """The newest visible message per circle, keyed by circle id."""
    if not circle_ids:
        return {}
    newest = (
        db.query(
            CircleMessage.circle_id.label("circle_id"),
            func.max(CircleMessage.id).label("message_id"),
        )
        .filter(
            CircleMessage.circle_id.in_(circle_ids),
            CircleMessage.is_hidden.is_(False),
        )
        .group_by(CircleMessage.circle_id)
        .subquery()
    )
    rows = (
        db.query(CircleMessage)
        .join(newest, CircleMessage.id == newest.c.message_id)
        .all()
    )
    return {message.circle_id: message for message in rows}


def _serialize_circles(
    db: Session, circles: List[HealingCircle], patient_id: int
) -> List[schemas.HealingCircleOut]:
    """Bundle the list view with counts, membership and live presence."""
    if not circles:
        return []
    circle_ids = [circle.id for circle in circles]

    member_counts = dict(
        db.query(CircleMembership.circle_id, func.count(CircleMembership.id))
        .filter(CircleMembership.circle_id.in_(circle_ids))
        .group_by(CircleMembership.circle_id)
        .all()
    )
    message_counts = dict(
        db.query(CircleMessage.circle_id, func.count(CircleMessage.id))
        .filter(
            CircleMessage.circle_id.in_(circle_ids),
            CircleMessage.is_hidden.is_(False),
        )
        .group_by(CircleMessage.circle_id)
        .all()
    )
    joined = {
        row.circle_id
        for row in db.query(CircleMembership)
        .filter(
            CircleMembership.circle_id.in_(circle_ids),
            CircleMembership.patient_id == patient_id,
        )
        .all()
    }
    last_messages = _last_messages(db, circle_ids)

    out: List[schemas.HealingCircleOut] = []
    for circle in circles:
        last = last_messages.get(circle.id)
        out.append(
            schemas.HealingCircleOut(
                id=circle.id,
                slug=circle.slug,
                name=circle.name,
                description=circle.description,
                topic=circle.topic,
                icon=circle.icon,
                is_active=bool(circle.is_active),
                member_count=int(member_counts.get(circle.id, 0)),
                message_count=int(message_counts.get(circle.id, 0)),
                online_count=hub.online(circle.id),
                is_member=circle.id in joined,
                last_message_preview=_preview(last.body) if last else None,
                last_message_at=last.created_at if last else None,
            )
        )
    return out


def _serialize_messages(
    db: Session, messages: List[CircleMessage], patient_id: int
) -> List[schemas.CircleMessageOut]:
    profiles = _profiles_for(db, [message.author_patient_id for message in messages])
    out: List[schemas.CircleMessageOut] = []
    for message in messages:
        handle, color = _identity(profiles.get(message.author_patient_id))
        out.append(
            schemas.CircleMessageOut(
                id=message.id,
                circle_id=message.circle_id,
                body=message.body,
                created_at=message.created_at,
                author_handle=handle,
                author_avatar_color=color,
                is_mine=(message.author_patient_id == patient_id),
            )
        )
    return out


def _message_event(circle_id: int, message: CircleMessage, profile: Optional[CommunityProfile]) -> dict:
    """The ``message`` WebSocket event payload for a freshly posted message."""
    handle, color = _identity(profile)
    payload = schemas.CircleMessageOut(
        id=message.id,
        circle_id=message.circle_id,
        body=message.body,
        created_at=message.created_at,
        author_handle=handle,
        author_avatar_color=color,
    )
    return {
        "type": "message",
        "circle_id": circle_id,
        "message": payload.model_dump(mode="json"),
    }


def _persist_message(
    db: Session, circle: HealingCircle, patient: Patient, body: str
) -> CircleMessage:
    """Append a message, bump the author's read marker and return the row."""
    membership = _membership(db, circle.id, patient.id)
    moment = utcnow()
    message = CircleMessage(
        circle_id=circle.id,
        author_patient_id=patient.id,
        body=body,
        created_at=moment,
    )
    db.add(message)
    if membership is not None:
        membership.last_read_at = moment
    db.commit()
    db.refresh(message)
    return message


def _presence_event(circle_id: int) -> dict:
    return {
        "type": "presence",
        "circle_id": circle_id,
        "online_count": hub.online(circle_id),
    }


# --------------------------------------------------------------------------- #
# HTTP: browse, join / leave
# --------------------------------------------------------------------------- #
@portal_router.get("", response_model=List[schemas.HealingCircleOut])
def list_circles(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List every active healing circle (newest activity first)."""
    patient = _linked_patient(db, current_user)
    circles = (
        db.query(HealingCircle)
        .filter(HealingCircle.is_active.is_(True))
        .order_by(HealingCircle.id)
        .all()
    )
    summaries = _serialize_circles(db, circles, patient.id)
    # Circles with recent chatter float to the top; quiet ones keep their order.
    summaries.sort(
        key=lambda item: (item.last_message_at is None, item.last_message_at or item.id),
        reverse=True,
    )
    return summaries


@portal_router.get("/{circle_id}", response_model=schemas.HealingCircleOut)
def get_circle(
    circle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Fetch a single circle's metadata."""
    patient = _linked_patient(db, current_user)
    circle = _get_circle_or_404(db, circle_id)
    return _serialize_circles(db, [circle], patient.id)[0]


@portal_router.post("/{circle_id}/join", response_model=schemas.HealingCircleOut)
def join_circle(
    circle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Join a circle (idempotent). Requires an opted-in community profile."""
    patient = _linked_patient(db, current_user)
    _require_profile(db, patient)
    circle = _get_circle_or_404(db, circle_id)
    if _membership(db, circle.id, patient.id) is None:
        db.add(CircleMembership(circle_id=circle.id, patient_id=patient.id))
        db.commit()
    return _serialize_circles(db, [circle], patient.id)[0]


@portal_router.delete("/{circle_id}/join", response_model=schemas.HealingCircleOut)
def leave_circle(
    circle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Leave a circle (idempotent)."""
    patient = _linked_patient(db, current_user)
    circle = _get_circle_or_404(db, circle_id)
    membership = _membership(db, circle.id, patient.id)
    if membership is not None:
        db.delete(membership)
        db.commit()
    return _serialize_circles(db, [circle], patient.id)[0]


# --------------------------------------------------------------------------- #
# HTTP: read & post the room history
# --------------------------------------------------------------------------- #
@portal_router.get(
    "/{circle_id}/messages", response_model=List[schemas.CircleMessageOut]
)
def list_messages(
    circle_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Read a room's recent history (members only; oldest message first)."""
    patient = _linked_patient(db, current_user)
    circle = _get_circle_or_404(db, circle_id)
    membership = _require_member(db, circle, patient)

    messages = (
        db.query(CircleMessage)
        .filter(
            CircleMessage.circle_id == circle.id,
            CircleMessage.is_hidden.is_(False),
        )
        .order_by(CircleMessage.created_at.desc(), CircleMessage.id.desc())
        .limit(limit)
        .all()
    )
    messages.reverse()  # oldest first, matching the chat UI

    membership.last_read_at = utcnow()
    db.commit()
    return _serialize_messages(db, messages, patient.id)


@portal_router.post(
    "/{circle_id}/messages",
    response_model=schemas.CircleMessageOut,
    status_code=status.HTTP_201_CREATED,
)
def post_message(
    circle_id: int,
    payload: schemas.CircleMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Post a message over HTTP (members only) and fan it out to the room."""
    patient = _linked_patient(db, current_user)
    circle = _get_circle_or_404(db, circle_id)
    _require_member(db, circle, patient)
    profile = _require_profile(db, patient)

    message = _persist_message(db, circle, patient, payload.body)
    hub.broadcast(circle.id, _message_event(circle.id, message, profile))
    return _serialize_messages(db, [message], patient.id)[0]


# --------------------------------------------------------------------------- #
# Staff moderation (super-admin / admin). Hiding a message is a "soft delete":
# the row is kept for the audit trail but excluded from every room listing.
# --------------------------------------------------------------------------- #
@staff_router.post(
    "/messages/{message_id}/hide",
    response_model=schemas.ModeratedCircleMessageOut,
)
def hide_circle_message(
    message_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """Hide a healing-circle message and record a HIDE_CIRCLE_MESSAGE event."""
    message = db.get(CircleMessage, message_id)
    if message is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Message not found"
        )

    message.is_hidden = True
    db.commit()
    db.refresh(message)

    audit.log_audit_event(
        db,
        current_user,
        audit.HIDE_CIRCLE_MESSAGE,
        target_type="circle_message",
        target_id=message.id,
        request=request,
        details={"circle_id": message.circle_id},
    )
    return schemas.ModeratedCircleMessageOut(
        message_id=message.id,
        circle_id=message.circle_id,
        is_hidden=bool(message.is_hidden),
    )


# --------------------------------------------------------------------------- #
# WebSocket: the live room
# --------------------------------------------------------------------------- #
def _ws_user(db: Session, token: str) -> Optional[User]:
    """Resolve a user from a query-string token, or ``None`` if unusable."""
    if not token:
        return None
    try:
        payload = decode_access_token(token)
    except HTTPException:
        return None
    subject = payload.get("sub")
    if subject is None:
        return None
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


async def _pump(websocket: WebSocket, queue: "asyncio.Queue[dict]") -> None:
    """Drain a connection's outbox to the socket until it closes."""
    try:
        while True:
            payload = await queue.get()
            await websocket.send_json(payload)
    except asyncio.CancelledError:
        raise
    except Exception:  # pragma: no cover - client vanished mid-send
        return


async def _handle_inbound(
    db: Session,
    websocket: WebSocket,
    circle: HealingCircle,
    patient: Patient,
    profile: CommunityProfile,
    raw: str,
) -> None:
    """Process one client -> server frame (message / typing)."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return
    if not isinstance(data, dict):
        return

    kind = data.get("type")
    if kind == "message":
        body = str(data.get("body") or "").strip()
        if not body:
            return
        body = body[:2000]
        message = _persist_message(db, circle, patient, body)
        hub.broadcast(circle.id, _message_event(circle.id, message, profile))
    elif kind == "typing":
        handle, color = _identity(profile)
        hub.broadcast(
            circle.id,
            {
                "type": "typing",
                "circle_id": circle.id,
                "handle": handle,
                "avatar_color": color,
            },
            exclude=websocket,
        )


@portal_router.websocket("/{circle_id}/ws")
async def circle_socket(
    websocket: WebSocket,
    circle_id: int,
    token: str = Query(default=""),
    db: Session = Depends(get_db),
) -> None:
    """The live room: join, exchange messages and observe presence."""
    # --- authenticate + authorise *before* accepting the socket ---
    user = _ws_user(db, token)
    if user is None:
        raise WebSocketException(
            code=_WS_UNAUTHORIZED, reason="Invalid or missing token"
        )
    if user.role != "patient":
        raise WebSocketException(
            code=_WS_FORBIDDEN, reason="Patient portal access only"
        )
    patient = db.query(Patient).filter(Patient.user_id == user.id).first()
    if patient is None:
        raise WebSocketException(
            code=_WS_FORBIDDEN, reason="No linked patient record"
        )
    profile = _profile_for(db, patient.id)
    if profile is None or not profile.opted_in:
        raise WebSocketException(code=_WS_FORBIDDEN, reason=_OPT_IN_REQUIRED)
    circle = db.get(HealingCircle, circle_id)
    if circle is None or not circle.is_active:
        raise WebSocketException(code=_WS_NOT_FOUND, reason="Circle not found")
    if _membership(db, circle.id, patient.id) is None:
        raise WebSocketException(code=_WS_FORBIDDEN, reason=_MEMBERSHIP_REQUIRED)

    await websocket.accept()
    queue = hub.register(circle.id, websocket)
    handle, color = _identity(profile)
    await websocket.send_json(
        {
            "type": "ready",
            "circle_id": circle.id,
            "online_count": hub.online(circle.id),
            "handle": handle,
            "avatar_color": color,
        }
    )
    pump = asyncio.create_task(_pump(websocket, queue))
    # Announce the newcomer to the members already in the room.
    hub.broadcast(circle.id, _presence_event(circle.id), exclude=websocket)

    try:
        while True:
            raw = await websocket.receive_text()
            await _handle_inbound(db, websocket, circle, patient, profile, raw)
    except WebSocketDisconnect:
        pass
    finally:
        pump.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await pump
        hub.unregister(circle.id, websocket)
        hub.broadcast(circle.id, _presence_event(circle.id), exclude=websocket)
