"""Nursing workspace routes: SBAR shift handover + the Nursing Ward Board.

Two ward-facing surfaces:

  * **SBAR shift handover** — the outgoing nurse writes a structured
    Situation / Background / Assessment / Recommendation note; the incoming
    shift acknowledges it. Anything unacknowledged stays flagged on the ward
    board so nothing is lost between shifts.
  * **Ward board** — every *admitted/active* patient (i.e. with an open
    encounter) in one acuity-sorted view, most-acute first (latest NEWS2 score
    descending). Each row bundles the head-to-toe picture a nurse needs at a
    glance: acuity band, allergies, active medication load, the last medication
    given, and whether a handover still awaits sign-off.

All routes are clinical-only (super admin / admin / doctor / nurse).
"""
from typing import List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

import schemas
from auth import CLINICAL_ROLES, require_roles
from database import get_db
from models import (
    Encounter,
    MedicationAdministration,
    NursingHandover,
    Patient,
    Prescription,
    User,
    Vitals,
    utcnow,
)
from news2 import RISK_ORDER

router = APIRouter(prefix="/nursing", tags=["nursing"])

_CLINICAL = require_roles(*CLINICAL_ROLES)

#: Free-text allergy values that mean "nothing to flag".
_NO_KNOWN_ALLERGIES = {
    "",
    "none",
    "none known",
    "n/a",
    "na",
    "nil",
    "no known allergies",
}


def _has_allergies(value: Optional[str]) -> bool:
    """True when a free-text allergy field represents a real allergy."""
    if not value:
        return False
    return value.strip().lower() not in _NO_KNOWN_ALLERGIES


# --------------------------------------------------------------------------- #
# SBAR shift handover
# --------------------------------------------------------------------------- #
@router.get("/handovers", response_model=List[schemas.NursingHandoverOut])
def list_handovers(
    patient_id: Optional[int] = Query(None, description="Filter to one patient"),
    unacknowledged_only: bool = Query(
        False, description="Return only handovers still awaiting sign-off"
    ),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """SBAR handovers, newest first (optionally filtered)."""
    query = db.query(NursingHandover)
    if patient_id is not None:
        query = query.filter(NursingHandover.patient_id == patient_id)
    if unacknowledged_only:
        query = query.filter(NursingHandover.acknowledged_at.is_(None))
    return (
        query.order_by(
            NursingHandover.created_at.desc(), NursingHandover.id.desc()
        )
        .limit(limit)
        .all()
    )


@router.post(
    "/handovers",
    response_model=schemas.NursingHandoverOut,
    status_code=status.HTTP_201_CREATED,
)
def create_handover(
    payload: schemas.NursingHandoverCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_CLINICAL),
):
    """Write a new SBAR shift handover for a patient."""
    patient = db.get(Patient, payload.patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )

    handover = NursingHandover(
        patient_id=payload.patient_id,
        author_user_id=current_user.id,
        shift=payload.shift,
        situation=payload.situation,
        background=payload.background,
        assessment=payload.assessment,
        recommendation=payload.recommendation,
    )
    db.add(handover)
    db.commit()
    db.refresh(handover)
    return handover


@router.patch(
    "/handovers/{handover_id}/acknowledge",
    response_model=schemas.NursingHandoverOut,
)
def acknowledge_handover(
    handover_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_CLINICAL),
):
    """Acknowledge (sign off) a handover as the incoming shift. Idempotent."""
    handover = db.get(NursingHandover, handover_id)
    if handover is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found"
        )
    if handover.acknowledged_at is None:
        handover.acknowledged_at = utcnow()
        handover.acknowledged_by_user_id = current_user.id
        db.commit()
        db.refresh(handover)
    return handover


# --------------------------------------------------------------------------- #
# Nursing ward board
# --------------------------------------------------------------------------- #
def _latest_open_encounters(db: Session) -> Tuple[List[Patient], dict]:
    """Every patient with an open encounter + their most recent open encounter."""
    rows = (
        db.query(Patient, Encounter)
        .join(Encounter, Encounter.patient_id == Patient.id)
        .filter(Encounter.status == "open")
        .order_by(Encounter.visit_date.desc(), Encounter.id.desc())
        .all()
    )
    patients: List[Patient] = []
    latest_encounter: dict = {}
    for patient, encounter in rows:
        if patient.id not in latest_encounter:
            patients.append(patient)
            latest_encounter[patient.id] = encounter
    return patients, latest_encounter


@router.get("/ward-board", response_model=List[schemas.WardBoardRowOut])
def ward_board(
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """Admitted/active patients ranked by NEWS2 acuity (most acute first)."""
    patients, latest_encounter = _latest_open_encounters(db)
    if not patients:
        return []

    # Latest vitals per patient, gathered newest-first so the first hit wins.
    latest_vitals: dict = {}
    vitals_rows = (
        db.query(Vitals, Encounter.patient_id)
        .join(Encounter, Vitals.encounter_id == Encounter.id)
        .order_by(Vitals.recorded_at.desc(), Vitals.id.desc())
        .all()
    )
    for reading, pid in vitals_rows:
        latest_vitals.setdefault(pid, reading)

    # Active medication load = prescriptions on open encounters.
    med_counts = dict(
        db.query(Encounter.patient_id, func.count(Prescription.id))
        .join(Prescription, Prescription.encounter_id == Encounter.id)
        .filter(Encounter.status == "open")
        .group_by(Encounter.patient_id)
        .all()
    )

    # Last time a dose was administered to each patient.
    last_administered = dict(
        db.query(
            MedicationAdministration.patient_id,
            func.max(MedicationAdministration.administered_at),
        )
        .group_by(MedicationAdministration.patient_id)
        .all()
    )

    # Patients with at least one handover still awaiting sign-off.
    pending_handover_patients: Set[int] = {
        pid
        for (pid,) in db.query(NursingHandover.patient_id)
        .filter(NursingHandover.acknowledged_at.is_(None))
        .distinct()
        .all()
    }

    rows_out: List[schemas.WardBoardRowOut] = []
    for patient in patients:
        encounter = latest_encounter[patient.id]
        reading = latest_vitals.get(patient.id)
        news2 = reading.news2 if reading is not None else None
        rows_out.append(
            schemas.WardBoardRowOut(
                patient_id=patient.id,
                patient_name=f"{patient.first_name} {patient.last_name}",
                patient_mrn=patient.mrn,
                encounter_id=encounter.id,
                encounter_status=encounter.status,
                news2_score=news2["score"] if news2 else 0,
                news2_risk=news2["risk"] if news2 else None,
                news2_risk_label=news2["risk_label"] if news2 else None,
                news2=schemas.News2Out.model_validate(news2) if news2 else None,
                escalation=bool(news2 and news2["escalation"]),
                allergies=patient.allergies,
                has_allergies=_has_allergies(patient.allergies),
                active_medication_count=med_counts.get(patient.id, 0),
                last_medication_administered_at=last_administered.get(patient.id),
                has_unacknowledged_handover=patient.id
                in pending_handover_patients,
            )
        )

    rows_out.sort(
        key=lambda row: (
            row.news2_score,
            RISK_ORDER.get(row.news2_risk or "", 0),
        ),
        reverse=True,
    )
    return rows_out[:limit]
