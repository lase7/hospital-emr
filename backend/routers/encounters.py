"""Encounter CRUD routes."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import CARE_TEAM_ROLES, CLINICAL_ROLES, MANAGE_ROLES, require_roles
from database import get_db
from models import Encounter, Patient, User

router = APIRouter(prefix="/encounters", tags=["encounters"])

_READ = require_roles(*CARE_TEAM_ROLES)
_CLINICAL = require_roles(*CLINICAL_ROLES)
_MANAGE = require_roles(*MANAGE_ROLES)


@router.get("/", response_model=List[schemas.EncounterOut])
def list_encounters(
    patient_id: Optional[int] = Query(None, description="Filter by patient"),
    status_filter: Optional[schemas.EncounterStatus] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """List encounters, optionally filtered by patient and/or status."""
    query = db.query(Encounter)
    if patient_id is not None:
        query = query.filter(Encounter.patient_id == patient_id)
    if status_filter is not None:
        query = query.filter(Encounter.status == status_filter)
    return (
        query.order_by(Encounter.visit_date.desc()).offset(skip).limit(limit).all()
    )


@router.post("/", response_model=schemas.EncounterOut, status_code=status.HTTP_201_CREATED)
def create_encounter(
    payload: schemas.EncounterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_CLINICAL),
):
    """Open a new encounter for a patient."""
    if db.get(Patient, payload.patient_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    doctor_id = payload.doctor_id or current_user.id
    if payload.doctor_id is not None and db.get(User, payload.doctor_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

    encounter = Encounter(
        patient_id=payload.patient_id,
        doctor_id=doctor_id,
        chief_complaint=payload.chief_complaint,
        diagnosis=payload.diagnosis,
        notes=payload.notes,
        status=payload.status,
    )
    if payload.visit_date is not None:
        encounter.visit_date = payload.visit_date

    db.add(encounter)
    db.commit()
    db.refresh(encounter)
    return encounter


@router.get("/{encounter_id}", response_model=schemas.EncounterOut)
def get_encounter(
    encounter_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """Fetch a single encounter."""
    encounter = db.get(Encounter, encounter_id)
    if encounter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
    return encounter


@router.put("/{encounter_id}", response_model=schemas.EncounterOut)
def update_encounter(
    encounter_id: int,
    payload: schemas.EncounterUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """Partially update an encounter (e.g. close it by setting status)."""
    encounter = db.get(Encounter, encounter_id)
    if encounter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(encounter, field, value)

    db.commit()
    db.refresh(encounter)
    return encounter


@router.delete("/{encounter_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_encounter(
    encounter_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_MANAGE),
):
    """Delete an encounter and its dependent vitals/prescriptions/labs."""
    encounter = db.get(Encounter, encounter_id)
    if encounter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")
    db.delete(encounter)
    db.commit()
    return None
