"""Care Team & Peer Buddy messaging (Patient Community Platform, Stage 2).

Two routers live in this module:

* ``portal_router`` (``/portal/messages/**``) — the patient inbox. A patient
  lists their conversations, starts (or reuses) a ``care_team`` chat with
  hospital staff or a ``peer_buddy`` chat with an opted-in community handle,
  reads a thread (which stamps ``last_read_at``), sends messages and toggles
  the per-conversation mute flag.
* ``staff_router`` (``/messages/**``) — the staff desk (doctors, nurses,
  admins). Staff list the ``care_team`` conversations they are part of and
  reply to patients.

Privacy & security contract (enforced here, not just in the UI):

* Only conversation participants can read a thread or send to it — anyone else
  receives ``403``.
* ``care_team`` threads connect a patient with staff and expose the staff
  member's real name + role.
* ``peer_buddy`` threads require *both* patients to be opted in
  (``CommunityProfile.opted_in``) and expose only their ``display_handle`` /
  ``avatar_color`` — never a real name, email or MRN. Peer threads never appear
  on the staff desk.
"""
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

import schemas
from auth import MESSAGING_STAFF_ROLES, require_patient, require_roles
from database import get_db
from models import (
    CommunityProfile,
    Conversation,
    ConversationParticipant,
    Message,
    Patient,
    User,
    utcnow,
)
from routers.portal import _linked_patient

portal_router = APIRouter(prefix="/portal/messages", tags=["messaging"])
staff_router = APIRouter(prefix="/messages", tags=["messaging"])

_staff_guard = require_roles(*MESSAGING_STAFF_ROLES)

# How much of the latest message body to show as an inbox preview.
PREVIEW_LENGTH = 80

_OPT_IN_REQUIRED = (
    "Join the community first — choose a display handle and accept the "
    "community guidelines before starting a peer-buddy chat."
)


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #
def _patient_for_user(db: Session, user_id: int) -> Optional[Patient]:
    return db.query(Patient).filter(Patient.user_id == user_id).first()


def _profile_for_patient(db: Session, patient_id: int) -> Optional[CommunityProfile]:
    return (
        db.query(CommunityProfile)
        .filter(CommunityProfile.patient_id == patient_id)
        .first()
    )


def _get_conversation_or_404(db: Session, conversation_id: int) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found"
        )
    return conversation


def _participant(
    db: Session, conversation_id: int, user_id: int
) -> Optional[ConversationParticipant]:
    return (
        db.query(ConversationParticipant)
        .filter(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        )
        .first()
    )


def _require_participant(
    db: Session, conversation: Conversation, user_id: int
) -> ConversationParticipant:
    """Return the caller's membership row, or raise 403 for outsiders."""
    participant = _participant(db, conversation.id, user_id)
    if participant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this conversation",
        )
    return participant


def _find_direct_conversation(
    db: Session, conversation_type: str, user_ids: List[int]
) -> Optional[Conversation]:
    """Find an existing 1:1 conversation of ``conversation_type`` for two users."""
    target = set(user_ids)
    candidate_ids = [
        row[0]
        for row in db.query(ConversationParticipant.conversation_id)
        .filter(ConversationParticipant.user_id.in_(target))
        .distinct()
        .all()
    ]
    for conv_id in candidate_ids:
        conversation = db.get(Conversation, conv_id)
        if conversation is None or conversation.conversation_type != conversation_type:
            continue
        if {p.user_id for p in conversation.participants} == target:
            return conversation
    return None


# --------------------------------------------------------------------------- #
# Serialisation helpers
# --------------------------------------------------------------------------- #
def _preview(body: str) -> str:
    text = (body or "").strip().replace("\n", " ")
    if len(text) <= PREVIEW_LENGTH:
        return text
    return text[: PREVIEW_LENGTH - 1].rstrip() + "\u2026"


def _last_message(db: Session, conversation_id: int) -> Optional[Message]:
    return (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .first()
    )


def _unread_count(
    db: Session,
    conversation_id: int,
    me_user_id: int,
    last_read_at,
) -> int:
    query = db.query(func.count(Message.id)).filter(
        Message.conversation_id == conversation_id,
        Message.sender_user_id != me_user_id,
    )
    if last_read_at is not None:
        query = query.filter(Message.created_at > last_read_at)
    return int(query.scalar() or 0)


def _identity_for_user(
    db: Session, conversation: Conversation, user: User
) -> Dict[str, Optional[str]]:
    """Sender identity, conversation-type aware (never leaks in peer threads)."""
    if conversation.conversation_type == "peer_buddy":
        patient = _patient_for_user(db, user.id)
        profile = _profile_for_patient(db, patient.id) if patient else None
        return {
            "sender_handle": profile.display_handle if profile else None,
            "sender_avatar_color": (profile.avatar_color or "brand") if profile else None,
            "sender_name": None,
            "sender_role": None,
        }

    # care_team: staff show their real name + role; patients their real name.
    if user.role in MESSAGING_STAFF_ROLES:
        return {
            "sender_handle": None,
            "sender_avatar_color": None,
            "sender_name": user.full_name,
            "sender_role": user.role,
        }
    patient = _patient_for_user(db, user.id)
    name = f"{patient.first_name} {patient.last_name}" if patient else user.full_name
    return {
        "sender_handle": None,
        "sender_avatar_color": None,
        "sender_name": name,
        "sender_role": "patient",
    }


def _serialize_messages(
    db: Session, conversation: Conversation, messages: List[Message], me_user_id: int
) -> List[schemas.MessageOut]:
    identities: Dict[int, Dict[str, Optional[str]]] = {}
    out: List[schemas.MessageOut] = []
    for message in messages:
        uid = message.sender_user_id
        if uid not in identities:
            sender = message.sender or db.get(User, uid)
            identities[uid] = (
                _identity_for_user(db, conversation, sender) if sender else {}
            )
        out.append(
            schemas.MessageOut(
                id=message.id,
                conversation_id=message.conversation_id,
                body=message.body,
                created_at=message.created_at,
                is_mine=(uid == me_user_id),
                **identities[uid],
            )
        )
    return out


def _counterpart_for_patient(
    db: Session, conversation: Conversation, me_user_id: int
) -> schemas.ConversationCounterpartOut:
    """The other party, as the patient sees them."""
    others = [p.user_id for p in conversation.participants if p.user_id != me_user_id]

    if conversation.conversation_type == "peer_buddy":
        other_id = others[0] if others else None
        user = db.get(User, other_id) if other_id else None
        patient = _patient_for_user(db, user.id) if user else None
        profile = _profile_for_patient(db, patient.id) if patient else None
        if profile is None:
            return schemas.ConversationCounterpartOut(display_name="Community member")
        return schemas.ConversationCounterpartOut(
            display_name=profile.display_handle,
            handle=profile.display_handle,
            avatar_color=profile.avatar_color or "brand",
        )

    for uid in others:
        candidate = db.get(User, uid)
        if candidate is not None and candidate.role in MESSAGING_STAFF_ROLES:
            return schemas.ConversationCounterpartOut(
                display_name=candidate.full_name,
                role=candidate.role,
                is_staff=True,
            )
    return schemas.ConversationCounterpartOut(display_name="Care team")


def _counterpart_for_staff(
    db: Session, conversation: Conversation, me_user_id: int
) -> schemas.ConversationCounterpartOut:
    """The patient, as staff see them (care_team only)."""
    others = [p.user_id for p in conversation.participants if p.user_id != me_user_id]
    for uid in others:
        candidate = db.get(User, uid)
        if candidate is None:
            continue
        if candidate.role == "patient":
            patient = _patient_for_user(db, candidate.id)
            if patient is not None:
                return schemas.ConversationCounterpartOut(
                    display_name=f"{patient.first_name} {patient.last_name}",
                    mrn=patient.mrn,
                    role="patient",
                )
    return schemas.ConversationCounterpartOut(display_name="Patient")


def _portal_summary(
    db: Session,
    conversation: Conversation,
    participant: ConversationParticipant,
    me_user_id: int,
) -> schemas.PortalConversationOut:
    last = _last_message(db, conversation.id)
    return schemas.PortalConversationOut(
        id=conversation.id,
        conversation_type=conversation.conversation_type,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        is_muted=bool(participant.is_muted),
        unread_count=_unread_count(
            db, conversation.id, me_user_id, participant.last_read_at
        ),
        last_message_preview=_preview(last.body) if last else None,
        last_message_at=last.created_at if last else None,
        counterpart=_counterpart_for_patient(db, conversation, me_user_id),
    )


# --------------------------------------------------------------------------- #
# Mutation helpers
# --------------------------------------------------------------------------- #
def _create_message(
    db: Session, conversation: Conversation, sender: User, body: str
) -> Message:
    """Append a message and bump the conversation's ``updated_at``."""
    moment = utcnow()
    message = Message(
        conversation_id=conversation.id,
        sender_user_id=sender.id,
        body=body,
        created_at=moment,
    )
    db.add(message)
    conversation.updated_at = moment
    # Sending implies the sender has caught up on the thread.
    participant = _participant(db, conversation.id, sender.id)
    if participant is not None:
        participant.last_read_at = moment
    db.commit()
    db.refresh(message)
    return message


def _new_direct_conversation(
    db: Session, conversation_type: str, user_ids: List[int]
) -> Conversation:
    conversation = Conversation(conversation_type=conversation_type)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    db.add_all(
        [
            ConversationParticipant(conversation_id=conversation.id, user_id=uid)
            for uid in user_ids
        ]
    )
    db.commit()
    return conversation


# --------------------------------------------------------------------------- #
# Patient portal — conversation list
# --------------------------------------------------------------------------- #
@portal_router.get(
    "/conversations", response_model=List[schemas.PortalConversationOut]
)
def list_my_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the caller's conversations (newest activity first)."""
    _linked_patient(db, current_user)  # ensure the caller has a linked chart
    memberships = (
        db.query(ConversationParticipant)
        .filter(ConversationParticipant.user_id == current_user.id)
        .all()
    )
    summaries = [
        _portal_summary(db, membership.conversation, membership, current_user.id)
        for membership in memberships
        if membership.conversation is not None
    ]
    summaries.sort(key=lambda item: item.updated_at, reverse=True)
    return summaries


# --------------------------------------------------------------------------- #
# Patient portal — start / reuse a conversation
# --------------------------------------------------------------------------- #
def _start_care_team(
    db: Session, payload: schemas.ConversationCreate, current_user: User
) -> schemas.PortalConversationOut:
    if payload.staff_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="staff_user_id is required for a care_team conversation",
        )
    if payload.staff_user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot start a conversation with yourself",
        )
    staff = db.get(User, payload.staff_user_id)
    if staff is None or not staff.is_active or staff.role not in MESSAGING_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected staff member is not available",
        )

    conversation = _find_direct_conversation(
        db, "care_team", [current_user.id, staff.id]
    )
    if conversation is None:
        conversation = _new_direct_conversation(
            db, "care_team", [current_user.id, staff.id]
        )
    participant = _require_participant(db, conversation, current_user.id)
    if payload.message:
        _create_message(db, conversation, current_user, payload.message)
    return _portal_summary(db, conversation, participant, current_user.id)


def _start_peer_buddy(
    db: Session, payload: schemas.ConversationCreate, current_user: User, patient: Patient
) -> schemas.PortalConversationOut:
    if not payload.peer_handle:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="peer_handle is required for a peer_buddy conversation",
        )

    _require_peer_opt_in(db, patient)

    handle = payload.peer_handle.strip()
    target_profile = (
        db.query(CommunityProfile)
        .filter(func.lower(CommunityProfile.display_handle) == handle.lower())
        .first()
    )
    if target_profile is None or not target_profile.opted_in:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No opted-in community member found with that handle",
        )

    target_patient = db.get(Patient, target_profile.patient_id)
    if target_patient is None or target_patient.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That community member cannot receive messages yet",
        )
    if target_patient.user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot start a conversation with yourself",
        )

    conversation = _find_direct_conversation(
        db, "peer_buddy", [current_user.id, target_patient.user_id]
    )
    if conversation is None:
        conversation = _new_direct_conversation(
            db, "peer_buddy", [current_user.id, target_patient.user_id]
        )
    participant = _require_participant(db, conversation, current_user.id)
    if payload.message:
        _create_message(db, conversation, current_user, payload.message)
    return _portal_summary(db, conversation, participant, current_user.id)


@portal_router.post(
    "/conversations",
    response_model=schemas.PortalConversationOut,
    status_code=status.HTTP_201_CREATED,
)
def start_conversation(
    payload: schemas.ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Start (or reuse) a care-team chat with staff or a peer-buddy chat."""
    patient = _linked_patient(db, current_user)
    if payload.conversation_type == "care_team":
        return _start_care_team(db, payload, current_user)
    return _start_peer_buddy(db, payload, current_user, patient)


# --------------------------------------------------------------------------- #
# Patient portal — helpers for the "New chat" picker
# --------------------------------------------------------------------------- #
@portal_router.get("/staff", response_model=List[schemas.StaffContactOut])
def list_staff_contacts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Hospital staff a patient may start a care-team chat with."""
    _linked_patient(db, current_user)
    return (
        db.query(User)
        .filter(
            User.role.in_(MESSAGING_STAFF_ROLES),
            User.is_active.is_(True),
            User.id != current_user.id,
        )
        .order_by(User.full_name)
        .all()
    )


@portal_router.get("/community", response_model=List[schemas.PeerContactOut])
def list_peer_contacts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Opted-in community members a patient may start a peer-buddy chat with.

    Pseudonymous by construction — only ``display_handle`` / ``avatar_color``.
    """
    patient = _linked_patient(db, current_user)
    profiles = (
        db.query(CommunityProfile)
        .filter(
            CommunityProfile.opted_in.is_(True),
            CommunityProfile.patient_id != patient.id,
        )
        .all()
    )
    contacts: List[schemas.PeerContactOut] = []
    for profile in profiles:
        target = db.get(Patient, profile.patient_id)
        if target is None or target.user_id is None:
            continue
        contacts.append(
            schemas.PeerContactOut(
                display_handle=profile.display_handle,
                avatar_color=profile.avatar_color or "brand",
            )
        )
    contacts.sort(key=lambda contact: contact.display_handle.lower())
    return contacts


def _require_peer_opt_in(db: Session, patient: Patient) -> None:
    """Peer-buddy threads are only writable by opted-in community members."""
    profile = _profile_for_patient(db, patient.id)
    if profile is None or not profile.opted_in:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=_OPT_IN_REQUIRED
        )


# --------------------------------------------------------------------------- #
# Patient portal — read a thread (and mark it read)
# --------------------------------------------------------------------------- #
@portal_router.get(
    "/conversations/{conversation_id}",
    response_model=schemas.ConversationThreadOut,
)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Fetch a thread's messages and stamp the caller's ``last_read_at``."""
    _linked_patient(db, current_user)
    conversation = _get_conversation_or_404(db, conversation_id)
    participant = _require_participant(db, conversation, current_user.id)

    participant.last_read_at = utcnow()
    db.commit()

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    return schemas.ConversationThreadOut(
        id=conversation.id,
        conversation_type=conversation.conversation_type,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        is_muted=bool(participant.is_muted),
        counterpart=_counterpart_for_patient(db, conversation, current_user.id),
        messages=_serialize_messages(db, conversation, messages, current_user.id),
    )


# --------------------------------------------------------------------------- #
# Patient portal — send a message
# --------------------------------------------------------------------------- #
@portal_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=schemas.MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def send_message(
    conversation_id: int,
    payload: schemas.MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Send a message into one of the caller's conversations."""
    patient = _linked_patient(db, current_user)
    conversation = _get_conversation_or_404(db, conversation_id)
    _require_participant(db, conversation, current_user.id)
    if conversation.conversation_type == "peer_buddy":
        # Peer-buddy replies carry the same opt-in requirement as starting one.
        _require_peer_opt_in(db, patient)
    message = _create_message(db, conversation, current_user, payload.body)
    return _serialize_messages(db, conversation, [message], current_user.id)[0]


# --------------------------------------------------------------------------- #
# Patient portal — mute toggle
# --------------------------------------------------------------------------- #
@portal_router.patch(
    "/conversations/{conversation_id}/mute",
    response_model=schemas.PortalConversationOut,
)
def set_conversation_mute(
    conversation_id: int,
    payload: Optional[schemas.ConversationMuteUpdate] = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Set — or, when no value is supplied, toggle — a conversation's mute flag."""
    _linked_patient(db, current_user)
    conversation = _get_conversation_or_404(db, conversation_id)
    participant = _require_participant(db, conversation, current_user.id)

    if payload is not None and payload.is_muted is not None:
        participant.is_muted = payload.is_muted
    else:
        participant.is_muted = not participant.is_muted
    db.commit()
    db.refresh(participant)
    return _portal_summary(db, conversation, participant, current_user.id)


# --------------------------------------------------------------------------- #
# Staff desk — list, read and reply to care-team conversations
# --------------------------------------------------------------------------- #
def _other_user_id(db: Session, conversation: Conversation, me_user_id: int) -> int:
    for participant in conversation.participants:
        if participant.user_id != me_user_id:
            return participant.user_id
    return me_user_id


def _staff_summary(
    db: Session,
    conversation: Conversation,
    participant: ConversationParticipant,
    me_user_id: int,
) -> schemas.StaffConversationOut:
    last = _last_message(db, conversation.id)
    counterpart = _counterpart_for_staff(db, conversation, me_user_id)
    patient = _patient_for_user(db, _other_user_id(db, conversation, me_user_id))
    return schemas.StaffConversationOut(
        id=conversation.id,
        conversation_type=conversation.conversation_type,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        unread_count=_unread_count(
            db, conversation.id, me_user_id, participant.last_read_at
        ),
        last_message_preview=_preview(last.body) if last else None,
        last_message_at=last.created_at if last else None,
        patient_id=patient.id if patient is not None else None,
        patient_name=counterpart.display_name,
        patient_mrn=counterpart.mrn,
    )


@staff_router.get(
    "/conversations", response_model=List[schemas.StaffConversationOut]
)
def list_staff_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """List the care-team conversations the logged-in staff member is part of."""
    memberships = (
        db.query(ConversationParticipant)
        .join(
            Conversation,
            ConversationParticipant.conversation_id == Conversation.id,
        )
        .filter(
            ConversationParticipant.user_id == current_user.id,
            Conversation.conversation_type == "care_team",
        )
        .all()
    )
    summaries = [
        _staff_summary(db, membership.conversation, membership, current_user.id)
        for membership in memberships
        if membership.conversation is not None
    ]
    summaries.sort(key=lambda item: item.updated_at, reverse=True)
    return summaries


@staff_router.post(
    "/conversations",
    response_model=schemas.StaffConversationOut,
    status_code=status.HTTP_201_CREATED,
)
def start_staff_conversation(
    payload: schemas.StaffConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """Open (or reuse) a care-team chat with a patient.

    Powers the triage rail's "Message Patient" shortcut so a clinician can
    reach out proactively — even before the patient has written in. The patient
    must have a linked portal login to take part.
    """
    patient = db.get(Patient, payload.patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )
    if patient.user_id is None or patient.user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This patient cannot receive messages yet",
        )

    conversation = _find_direct_conversation(
        db, "care_team", [current_user.id, patient.user_id]
    )
    if conversation is None:
        conversation = _new_direct_conversation(
            db, "care_team", [current_user.id, patient.user_id]
        )
    participant = _require_participant(db, conversation, current_user.id)
    if payload.message:
        _create_message(db, conversation, current_user, payload.message)
    return _staff_summary(db, conversation, participant, current_user.id)


def _require_care_team(db: Session, conversation: Conversation) -> None:
    if conversation.conversation_type != "care_team":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff may only access care_team conversations",
        )


@staff_router.get(
    "/conversations/{conversation_id}",
    response_model=schemas.ConversationThreadOut,
)
def get_staff_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """Read a care-team thread (and mark it read for the staff member)."""
    conversation = _get_conversation_or_404(db, conversation_id)
    _require_care_team(db, conversation)
    participant = _require_participant(db, conversation, current_user.id)

    participant.last_read_at = utcnow()
    db.commit()

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    return schemas.ConversationThreadOut(
        id=conversation.id,
        conversation_type=conversation.conversation_type,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        is_muted=bool(participant.is_muted),
        counterpart=_counterpart_for_staff(db, conversation, current_user.id),
        messages=_serialize_messages(db, conversation, messages, current_user.id),
    )


@staff_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=schemas.MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def send_staff_message(
    conversation_id: int,
    payload: schemas.MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """Reply to a patient within a care-team conversation."""
    conversation = _get_conversation_or_404(db, conversation_id)
    _require_care_team(db, conversation)
    _require_participant(db, conversation, current_user.id)
    message = _create_message(db, conversation, current_user, payload.body)
    return _serialize_messages(db, conversation, [message], current_user.id)[0]
