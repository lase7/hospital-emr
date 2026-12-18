"""Daily Mood & Spirit Check-In routes (Patient Community Platform, Stage 3).

Two routers live in this module:

* ``portal_router`` (``/portal/check-ins``) — patient self-service. A patient
  lists their own check-in history (with a ``checked_in_today`` flag and a
  current streak), logs today's mood + optional note, and can escalate a logged
  check-in to their care team / chaplain in one tap. Flagged moods (lonely /
  overwhelmed / tired) earn a smart ``support_response`` that pairs a matched,
  comforting scripture with a suggested support lounge.

* ``staff_router`` (``/check-ins``) — the clinical triage rail. Staff (super
  admin / admin / doctor / nurse) see every shared, unacknowledged check-in
  (newest first) and acknowledge them once they have followed up.

Privacy & security contract (enforced here, not just in the UI):

* The portal routes are self-scoped through ``require_patient`` +
  ``_linked_patient``; a check-in can only ever be read or escalated by its
  owner (anything else is ``404``).
* The staff routes require a clinical role; a patient or a non-clinical role
  receives ``403``.
"""
from datetime import date, datetime, timedelta
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

import schemas
from auth import CLINICAL_ROLES, require_patient, require_roles
from database import get_db
from models import Lounge, MoodCheckIn, Scripture, User, utcnow
from routers.portal import _linked_patient

portal_router = APIRouter(prefix="/portal/check-ins", tags=["check-ins"])
staff_router = APIRouter(prefix="/check-ins", tags=["check-ins"])

_staff_guard = require_roles(*CLINICAL_ROLES)

# Flagged moods earn a comforting, scripture-backed support response:
#   mood -> (scripture category, suggested lounge slug, empathetic message)
SUPPORT_PLANS: Dict[str, Dict[str, str]] = {
    "lonely": {
        "category": "hope",
        "lounge_slug": "daily-encouragement",
        "message": (
            "You are not alone \u2014 even on the quiet days. Let this verse and a "
            "warm community hold you today."
        ),
    },
    "overwhelmed": {
        "category": "peace",
        "lounge_slug": "chronic-care-warriors",
        "message": (
            "Take a slow breath. You do not have to carry all of this at once \u2014 "
            "one gentle step is enough for today."
        ),
    },
    "tired": {
        "category": "strength",
        "lounge_slug": "recovery-rehab",
        "message": (
            "Rest is part of healing, not a failure. Be gentle with yourself and "
            "let these words renew your strength."
        ),
    },
}


# --------------------------------------------------------------------------- #
# Streak / history helpers
# --------------------------------------------------------------------------- #
def _utc_today() -> date:
    """Today's date in naive-UTC terms (matching how ``created_at`` is stored)."""
    return utcnow().date()


def _as_date(moment: datetime) -> date:
    return moment.date() if isinstance(moment, datetime) else moment


def _checked_in_today(check_ins: List[MoodCheckIn]) -> bool:
    today = _utc_today()
    return any(_as_date(check_in.created_at) == today for check_in in check_ins)


def _streak(check_ins: List[MoodCheckIn]) -> int:
    """Consecutive-day streak of check-ins ending today (or yesterday).

    Missing today alone does not break the streak (the day is still young), but
    two consecutive missed days does.
    """
    days = {_as_date(check_in.created_at) for check_in in check_ins}
    if not days:
        return 0
    today = _utc_today()
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


# --------------------------------------------------------------------------- #
# Smart support-response generation
# --------------------------------------------------------------------------- #
def _matched_scripture(
    db: Session, category: str, seed: int
) -> Scripture | None:
    """Pick a comforting scripture in ``category`` (deterministic rotation)."""
    matches = (
        db.query(Scripture)
        .filter(Scripture.category == category)
        .order_by(Scripture.id)
        .all()
    )
    if not matches:
        return None
    return matches[seed % len(matches)]


def _matched_lounge(db: Session, slug: str | None) -> Lounge | None:
    if not slug:
        return None
    return db.query(Lounge).filter(Lounge.slug == slug).first()


def _support_response(
    db: Session, mood: str, seed: int
) -> schemas.SupportResponseOut | None:
    """Build the empathetic support payload for a flagged mood, else ``None``."""
    plan = SUPPORT_PLANS.get(mood)
    if plan is None:
        return None
    scripture = _matched_scripture(db, plan["category"], seed)
    lounge = _matched_lounge(db, plan["lounge_slug"])
    return schemas.SupportResponseOut(
        message=plan["message"],
        scripture=schemas.ScriptureOut.model_validate(scripture) if scripture else None,
        suggested_lounge=schemas.LoungeOut.model_validate(lounge) if lounge else None,
        escalation_available=True,
    )


def _staff_view(check_in: MoodCheckIn) -> schemas.StaffMoodAlertOut:
    """Serialise a shared check-in for the staff triage rail."""
    return schemas.StaffMoodAlertOut(
        id=check_in.id,
        mood=check_in.mood,
        note=check_in.note,
        shared_with_care_team=bool(check_in.shared_with_care_team),
        created_at=check_in.created_at,
        patient_id=check_in.patient_id,
        patient_name=check_in.patient_name,
        patient_mrn=check_in.patient_mrn,
    )


# --------------------------------------------------------------------------- #
# Patient portal — history + daily check-in
# --------------------------------------------------------------------------- #
@portal_router.get("", response_model=schemas.MoodCheckInHistoryOut)
def list_my_check_ins(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the caller's own check-ins (newest first) + streak metadata."""
    patient = _linked_patient(db, current_user)
    rows = (
        db.query(MoodCheckIn)
        .filter(MoodCheckIn.patient_id == patient.id)
        .order_by(MoodCheckIn.created_at.desc(), MoodCheckIn.id.desc())
        .all()
    )
    return schemas.MoodCheckInHistoryOut(
        checked_in_today=_checked_in_today(rows),
        streak=_streak(rows),
        check_ins=[schemas.MoodCheckInOut.model_validate(row) for row in rows],
    )


@portal_router.post(
    "",
    response_model=schemas.MoodCheckInCreateOut,
    status_code=status.HTTP_201_CREATED,
)
def create_check_in(
    payload: schemas.MoodCheckInCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Log today's mood + optional note, returning a smart support response."""
    patient = _linked_patient(db, current_user)
    check_in = MoodCheckIn(
        patient_id=patient.id,
        mood=payload.mood,
        note=payload.note,
        shared_with_care_team=payload.shared_with_care_team,
    )
    db.add(check_in)
    db.commit()
    db.refresh(check_in)

    return schemas.MoodCheckInCreateOut(
        check_in=schemas.MoodCheckInOut.model_validate(check_in),
        support_response=_support_response(db, check_in.mood, check_in.id),
    )


@portal_router.patch(
    "/{check_in_id}/share", response_model=schemas.MoodCheckInOut
)
def share_check_in(
    check_in_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Escalate one of the caller's own check-ins to the care team (1 click).

    Escalating a check-in that had not previously been shared (re)opens it on
    the triage rail by clearing any stale acknowledgement.
    """
    patient = _linked_patient(db, current_user)
    check_in = db.get(MoodCheckIn, check_in_id)
    if check_in is None or check_in.patient_id != patient.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Check-in not found"
        )
    if not check_in.shared_with_care_team:
        check_in.shared_with_care_team = True
        check_in.care_team_acknowledged_at = None
        check_in.acknowledged_by_user_id = None
        db.commit()
        db.refresh(check_in)
    return check_in


# --------------------------------------------------------------------------- #
# Staff triage rail — shared, unacknowledged alerts
# --------------------------------------------------------------------------- #
@staff_router.get("/alerts", response_model=List[schemas.StaffMoodAlertOut])
def list_mood_alerts(
    db: Session = Depends(get_db),
    _user: User = Depends(_staff_guard),
):
    """List shared, unacknowledged check-ins (newest first)."""
    rows = (
        db.query(MoodCheckIn)
        .filter(
            MoodCheckIn.shared_with_care_team.is_(True),
            MoodCheckIn.care_team_acknowledged_at.is_(None),
        )
        .order_by(MoodCheckIn.created_at.desc(), MoodCheckIn.id.desc())
        .all()
    )
    return [_staff_view(row) for row in rows]


@staff_router.patch(
    "/{check_in_id}/acknowledge", response_model=schemas.StaffMoodAlertOut
)
def acknowledge_check_in(
    check_in_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_guard),
):
    """Mark a shared check-in as acknowledged by the logged-in staff member."""
    check_in = db.get(MoodCheckIn, check_in_id)
    if check_in is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Check-in not found"
        )
    if not check_in.shared_with_care_team:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This check-in was not shared with the care team",
        )
    if check_in.care_team_acknowledged_at is None:
        check_in.care_team_acknowledged_at = utcnow()
        check_in.acknowledged_by_user_id = current_user.id
        db.commit()
        db.refresh(check_in)
    return _staff_view(check_in)
