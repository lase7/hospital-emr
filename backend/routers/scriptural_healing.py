"""Scriptural Healing (spiritual care) routes.

Two routers live in this module:

* ``portal_router`` (``/portal/**``) — patient self-service. Patients browse the
  curated scripture library (with a deterministic "Verse of the Day") and submit
  / list their own prayer & chaplaincy-support requests. Every route is
  self-scoped through ``require_patient`` + ``_linked_patient``.
* ``staff_router`` (``/prayer-requests``) — the chaplaincy/staff review desk.
  Staff may list every request and mark one as "prayed for"; a request's patient
  identity is *hidden* whenever ``is_anonymous`` is set.
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import CHAPLAINCY_ROLES, require_patient, require_roles
from database import get_db
from models import PrayerRequest, Scripture, User, utcnow
from routers.portal import _linked_patient

portal_router = APIRouter(prefix="/portal", tags=["scriptural-healing"])
staff_router = APIRouter(prefix="/prayer-requests", tags=["chaplaincy"])

_chaplaincy = require_roles(*CHAPLAINCY_ROLES)


def verse_of_the_day(scriptures: List[Scripture]) -> Optional[Scripture]:
    """Deterministically pick one scripture per calendar day.

    ``scriptures`` must already be in a stable order (e.g. by ``id``); the same
    set of verses therefore always yields the same "Verse of the Day" for a
    given date, and it does not change when a category filter is applied.
    """
    if not scriptures:
        return None
    return scriptures[date.today().toordinal() % len(scriptures)]


def _staff_view(request: PrayerRequest) -> schemas.StaffPrayerRequestOut:
    """Serialise a request for staff, hiding the patient when anonymous."""
    anonymous = bool(request.is_anonymous)
    patient = request.patient
    return schemas.StaffPrayerRequestOut(
        id=request.id,
        request_text=request.request_text,
        is_anonymous=anonymous,
        status=request.status,
        created_at=request.created_at,
        patient_id=None if anonymous else request.patient_id,
        patient_name=None
        if anonymous
        else (f"{patient.first_name} {patient.last_name}" if patient else None),
        patient_mrn=None if anonymous else (patient.mrn if patient else None),
        prayed_at=request.prayed_at,
    )


# --------------------------------------------------------------------------- #
# Patient portal
# --------------------------------------------------------------------------- #
@portal_router.get("/scriptures", response_model=schemas.ScriptureFeedOut)
def list_scriptures(
    category: Optional[schemas.ScriptureCategory] = Query(
        None, description="Filter scriptures by category"
    ),
    db: Session = Depends(get_db),
    _user: User = Depends(require_patient),
):
    """List scriptures (optionally filtered) plus the deterministic daily verse."""
    ordered = db.query(Scripture).order_by(Scripture.id).all()
    query = db.query(Scripture)
    if category is not None:
        query = query.filter(Scripture.category == category)
    scriptures = query.order_by(Scripture.id).all()
    return schemas.ScriptureFeedOut(
        verse_of_the_day=verse_of_the_day(ordered),
        count=len(scriptures),
        scriptures=scriptures,
    )


@portal_router.get(
    "/prayer-requests", response_model=List[schemas.PrayerRequestOut]
)
def list_my_prayer_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the signed-in patient's own prayer requests (newest first)."""
    patient = _linked_patient(db, current_user)
    return (
        db.query(PrayerRequest)
        .filter(PrayerRequest.patient_id == patient.id)
        .order_by(PrayerRequest.created_at.desc(), PrayerRequest.id.desc())
        .all()
    )


@portal_router.post(
    "/prayer-requests",
    response_model=schemas.PrayerRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_prayer_request(
    payload: schemas.PrayerRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Submit a new prayer / chaplaincy-support request for the caller."""
    patient = _linked_patient(db, current_user)
    request = PrayerRequest(
        patient_id=patient.id,
        request_text=payload.request_text,
        is_anonymous=payload.is_anonymous,
        status="pending",
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


# --------------------------------------------------------------------------- #
# Staff / chaplaincy desk
# --------------------------------------------------------------------------- #
@staff_router.get("", response_model=List[schemas.StaffPrayerRequestOut])
def list_all_prayer_requests(
    status_filter: Optional[schemas.PrayerRequestStatus] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _user: User = Depends(_chaplaincy),
):
    """List every prayer request (newest first) for chaplaincy review."""
    query = db.query(PrayerRequest)
    if status_filter is not None:
        query = query.filter(PrayerRequest.status == status_filter)
    requests = query.order_by(
        PrayerRequest.created_at.desc(), PrayerRequest.id.desc()
    ).all()
    return [_staff_view(request) for request in requests]


@staff_router.patch(
    "/{request_id}/mark-prayed", response_model=schemas.StaffPrayerRequestOut
)
def mark_prayer_request_prayed(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_chaplaincy),
):
    """Mark a request as prayed for (idempotent for already-prayed requests)."""
    request = db.get(PrayerRequest, request_id)
    if request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prayer request not found"
        )
    if request.status != "prayed_for":
        request.status = "prayed_for"
        request.prayed_at = utcnow()
        request.prayed_by = current_user.id
        db.commit()
        db.refresh(request)
    return _staff_view(request)
