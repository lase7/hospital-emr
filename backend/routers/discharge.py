"""Discharge summary / TTO (To Take Out) workflow.

A clinician drafts a structured :class:`~models.DischargeSummary`, which can be
edited freely while it is a ``draft``. Signing it (``POST .../sign``) locks the
document against further edits and stamps ``signed_at`` / ``signed_by_user_id``;
releasing it stamps ``released_to_patient_at`` so it becomes visible in the
patient portal. Only signed *and* released summaries are ever shown to a patient.

Routes
------
* ``GET  /patients/{patient_id}/discharge-summaries`` — staff list (any care-team role).
* ``POST /patients/{patient_id}/discharge-summaries`` — draft (auto-suggests the
  latest diagnosis + active TTO medications); clinical roles.
* ``PATCH /discharge-summaries/{id}`` — edit a draft (409 once signed); clinical.
* ``POST /discharge-summaries/{id}/sign`` — sign & (optionally) release; a
  prescribing decision retained on the audit trail.
* ``GET  /portal/discharge-summaries`` — the caller's own signed, released docs.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

import audit
import schemas
from auth import CARE_TEAM_ROLES, CLINICAL_ROLES, require_patient, require_roles
from database import get_db
from models import (
    DischargeSummary,
    Encounter,
    Patient,
    Prescription,
    User,
    utcnow,
)
from routers.portal import _linked_patient

router = APIRouter(tags=["discharge"])

_READ = require_roles(*CARE_TEAM_ROLES)
_CREATE = require_roles(*CLINICAL_ROLES)
# Signing a discharge summary is a prescriber-level action.
_SIGN = require_roles("super_admin", "admin", "doctor")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _get_patient_or_404(db: Session, patient_id: int) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )
    return patient


def _resolve_tto(
    db: Session, ids: Optional[List[int]]
) -> List[schemas.TtoMedicationOut]:
    """Resolve a list of prescription ids to TTO medication rows (order kept)."""
    if not ids:
        return []
    rows = (
        db.query(Prescription)
        .filter(Prescription.id.in_([int(i) for i in ids]))
        .all()
    )
    by_id = {row.id: row for row in rows}
    ordered = [by_id[int(i)] for i in ids if int(i) in by_id]
    return [
        schemas.TtoMedicationOut(
            id=row.id,
            medication_name=row.medication_name,
            dosage=row.dosage,
            frequency=row.frequency,
            duration_days=row.duration_days,
            is_tto=row.is_tto,
        )
        for row in ordered
    ]


def _latest_encounter(db: Session, patient_id: int) -> Optional[Encounter]:
    return (
        db.query(Encounter)
        .filter(Encounter.patient_id == patient_id)
        .order_by(Encounter.visit_date.desc(), Encounter.id.desc())
        .first()
    )


def _active_tto_ids(db: Session, patient_id: int) -> List[int]:
    """Prescription ids the patient currently holds that are flagged TTO."""
    rows = (
        db.query(Prescription)
        .join(Encounter, Prescription.encounter_id == Encounter.id)
        .filter(
            Encounter.patient_id == patient_id,
            Prescription.is_tto.is_(True),
        )
        .order_by(Prescription.id.desc())
        .all()
    )
    return [row.id for row in rows]


def _serialize(
    db: Session, summary: DischargeSummary
) -> schemas.DischargeSummaryOut:
    return schemas.DischargeSummaryOut(
        id=summary.id,
        patient_id=summary.patient_id,
        encounter_id=summary.encounter_id,
        author_user_id=summary.author_user_id,
        status=summary.status,
        primary_diagnosis=summary.primary_diagnosis,
        clinical_summary=summary.clinical_summary,
        procedures_performed=summary.procedures_performed,
        follow_up_plan=summary.follow_up_plan,
        red_flag_advice=summary.red_flag_advice,
        tto_medication_ids=list(summary.tto_medication_ids or []),
        signed_at=summary.signed_at,
        signed_by_user_id=summary.signed_by_user_id,
        signed_by_name=summary.signed_by_name,
        released_to_patient_at=summary.released_to_patient_at,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        patient_name=summary.patient_name,
        patient_mrn=summary.patient_mrn,
        tto_medications=_resolve_tto(db, summary.tto_medication_ids),
    )


# --------------------------------------------------------------------------- #
# Staff routes
# --------------------------------------------------------------------------- #
@router.get(
    "/patients/{patient_id}/discharge-summaries",
    response_model=List[schemas.DischargeSummaryOut],
)
def list_discharge_summaries(
    patient_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """List a patient's discharge summaries, newest first."""
    _get_patient_or_404(db, patient_id)
    rows = (
        db.query(DischargeSummary)
        .filter(DischargeSummary.patient_id == patient_id)
        .order_by(DischargeSummary.created_at.desc(), DischargeSummary.id.desc())
        .all()
    )
    return [_serialize(db, row) for row in rows]


@router.post(
    "/patients/{patient_id}/discharge-summaries",
    response_model=schemas.DischargeSummaryOut,
    status_code=status.HTTP_201_CREATED,
)
def create_discharge_summary(
    patient_id: int,
    payload: schemas.DischargeSummaryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_CREATE),
):
    """Start a draft discharge summary, auto-suggesting defaults.

    Blank fields are filled from the chart: ``encounter_id`` and
    ``primary_diagnosis`` come from the patient's latest encounter and
    ``tto_medication_ids`` from their active TTO prescriptions.
    """
    _get_patient_or_404(db, patient_id)

    latest = _latest_encounter(db, patient_id)
    encounter_id = payload.encounter_id or (latest.id if latest is not None else None)
    if encounter_id is not None and db.get(Encounter, encounter_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found"
        )

    primary_diagnosis = payload.primary_diagnosis
    if not (primary_diagnosis or "").strip() and latest is not None:
        primary_diagnosis = latest.diagnosis

    tto_ids = payload.tto_medication_ids or _active_tto_ids(db, patient_id)

    summary = DischargeSummary(
        patient_id=patient_id,
        encounter_id=encounter_id,
        author_user_id=current_user.id,
        status="draft",
        primary_diagnosis=primary_diagnosis,
        clinical_summary=payload.clinical_summary,
        procedures_performed=payload.procedures_performed,
        follow_up_plan=payload.follow_up_plan,
        red_flag_advice=payload.red_flag_advice,
        tto_medication_ids=list(tto_ids),
    )
    db.add(summary)
    db.commit()
    db.refresh(summary)
    return _serialize(db, summary)


@router.get(
    "/discharge-summaries/{summary_id}",
    response_model=schemas.DischargeSummaryOut,
)
def get_discharge_summary(
    summary_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """Fetch a single discharge summary."""
    summary = db.get(DischargeSummary, summary_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Discharge summary not found"
        )
    return _serialize(db, summary)


@router.patch(
    "/discharge-summaries/{summary_id}",
    response_model=schemas.DischargeSummaryOut,
)
def update_discharge_summary(
    summary_id: int,
    payload: schemas.DischargeSummaryUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_CREATE),
):
    """Edit a **draft** discharge summary (a signed one is immutable -> 409)."""
    summary = db.get(DischargeSummary, summary_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Discharge summary not found"
        )
    if summary.status == "signed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A signed discharge summary is locked and cannot be edited",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "encounter_id" in updates and updates["encounter_id"] is not None:
        if db.get(Encounter, updates["encounter_id"]) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found"
            )
    for field, value in updates.items():
        setattr(summary, field, value)

    db.commit()
    db.refresh(summary)
    return _serialize(db, summary)


@router.post(
    "/discharge-summaries/{summary_id}/sign",
    response_model=schemas.DischargeSummaryOut,
)
def sign_discharge_summary(
    summary_id: int,
    payload: schemas.SignDischargeSummaryIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_SIGN),
):
    """Sign (lock) a discharge summary and, by default, release it to the patient.

    Signing is a clinical decision: it is stamped with the signing user and
    retained on the audit trail (``SIGN_DISCHARGE_SUMMARY``).
    """
    summary = db.get(DischargeSummary, summary_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Discharge summary not found"
        )
    if summary.status == "signed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Discharge summary has already been signed",
        )

    summary.status = "signed"
    summary.signed_at = utcnow()
    summary.signed_by_user_id = current_user.id
    if payload.release_to_patient and summary.released_to_patient_at is None:
        summary.released_to_patient_at = utcnow()
    db.commit()
    db.refresh(summary)

    audit.log_audit_event(
        db,
        current_user,
        audit.SIGN_DISCHARGE_SUMMARY,
        target_type="discharge_summary",
        target_id=summary.id,
        patient_id=summary.patient_id,
        request=request,
        details={
            "released_to_patient": summary.released_to_patient_at is not None,
            "primary_diagnosis": summary.primary_diagnosis,
        },
    )
    return _serialize(db, summary)


# --------------------------------------------------------------------------- #
# Patient portal
# --------------------------------------------------------------------------- #
@router.get(
    "/portal/discharge-summaries",
    response_model=List[schemas.PortalDischargeSummaryOut],
)
def list_my_discharge_summaries(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """The caller's own signed *and* released discharge summaries (newest first)."""
    patient = _linked_patient(db, current_user)
    rows = (
        db.query(DischargeSummary)
        .filter(
            DischargeSummary.patient_id == patient.id,
            DischargeSummary.status == "signed",
            DischargeSummary.released_to_patient_at.isnot(None),
        )
        .order_by(DischargeSummary.signed_at.desc(), DischargeSummary.id.desc())
        .all()
    )
    return [
        schemas.PortalDischargeSummaryOut(
            id=row.id,
            primary_diagnosis=row.primary_diagnosis,
            clinical_summary=row.clinical_summary,
            procedures_performed=row.procedures_performed,
            follow_up_plan=row.follow_up_plan,
            red_flag_advice=row.red_flag_advice,
            signed_at=row.signed_at,
            released_to_patient_at=row.released_to_patient_at,
            created_at=row.created_at,
            tto_medications=_resolve_tto(db, row.tto_medication_ids),
        )
        for row in rows
    ]
