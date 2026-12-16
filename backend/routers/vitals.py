"""Vitals CRUD routes."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import CLINICAL_ROLES, MANAGE_ROLES, require_roles
from database import get_db
from models import Encounter, User, Vitals

router = APIRouter(prefix="/vitals", tags=["vitals"])

_CLINICAL = require_roles(*CLINICAL_ROLES)
_MANAGE = require_roles(*MANAGE_ROLES)


@router.get("/", response_model=List[schemas.VitalsOut])
def list_vitals(
    encounter_id: Optional[int] = Query(None, description="Filter by encounter"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """List vitals, optionally scoped to a single encounter."""
    query = db.query(Vitals)
    if encounter_id is not None:
        query = query.filter(Vitals.encounter_id == encounter_id)
    return (
        query.order_by(Vitals.recorded_at.desc()).offset(skip).limit(limit).all()
    )


@router.post("/", response_model=schemas.VitalsOut, status_code=status.HTTP_201_CREATED)
def create_vitals(
    payload: schemas.VitalsCreate,
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """Record a set of vitals against an encounter."""
    if db.get(Encounter, payload.encounter_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")

    data = payload.model_dump(exclude={"recorded_at"})
    vitals = Vitals(**data)
    if payload.recorded_at is not None:
        vitals.recorded_at = payload.recorded_at

    db.add(vitals)
    db.commit()
    db.refresh(vitals)
    return vitals


@router.get("/{vitals_id}", response_model=schemas.VitalsOut)
def get_vitals(
    vitals_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """Fetch a single vitals record."""
    vitals = db.get(Vitals, vitals_id)
    if vitals is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vitals not found")
    return vitals


@router.put("/{vitals_id}", response_model=schemas.VitalsOut)
def update_vitals(
    vitals_id: int,
    payload: schemas.VitalsUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """Partially update a vitals record."""
    vitals = db.get(Vitals, vitals_id)
    if vitals is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vitals not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(vitals, field, value)

    db.commit()
    db.refresh(vitals)
    return vitals


@router.delete("/{vitals_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vitals(
    vitals_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_MANAGE),
):
    """Delete a vitals record."""
    vitals = db.get(Vitals, vitals_id)
    if vitals is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vitals not found")
    db.delete(vitals)
    db.commit()
    return None
