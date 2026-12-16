"""Prescription CRUD routes."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import CARE_TEAM_ROLES, CLINICAL_ROLES, MANAGE_ROLES, require_roles
from database import get_db
from models import Encounter, InventoryItem, Prescription, User

router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])

_READ = require_roles(*CARE_TEAM_ROLES)
_WRITE = require_roles(*CLINICAL_ROLES)
_MANAGE = require_roles(*MANAGE_ROLES)


@router.get("/", response_model=List[schemas.PrescriptionOut])
def list_prescriptions(
    encounter_id: Optional[int] = Query(None, description="Filter by encounter"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """List prescriptions, optionally scoped to a single encounter."""
    query = db.query(Prescription)
    if encounter_id is not None:
        query = query.filter(Prescription.encounter_id == encounter_id)
    return query.order_by(Prescription.id).offset(skip).limit(limit).all()


@router.post("/", response_model=schemas.PrescriptionOut, status_code=status.HTTP_201_CREATED)
def create_prescription(
    payload: schemas.PrescriptionCreate,
    db: Session = Depends(get_db),
    _: User = Depends(_WRITE),
):
    """Prescribe a medication for an encounter."""
    if db.get(Encounter, payload.encounter_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")

    if payload.inventory_item_id is not None and db.get(
        InventoryItem, payload.inventory_item_id
    ) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found"
        )

    prescription = Prescription(**payload.model_dump())
    db.add(prescription)
    db.commit()
    db.refresh(prescription)
    return prescription


@router.get("/{prescription_id}", response_model=schemas.PrescriptionOut)
def get_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """Fetch a single prescription."""
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    return prescription


@router.put("/{prescription_id}", response_model=schemas.PrescriptionOut)
def update_prescription(
    prescription_id: int,
    payload: schemas.PrescriptionUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_WRITE),
):
    """Partially update a prescription."""
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(prescription, field, value)

    db.commit()
    db.refresh(prescription)
    return prescription


@router.delete("/{prescription_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_MANAGE),
):
    """Delete a prescription."""
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    db.delete(prescription)
    db.commit()
    return None
