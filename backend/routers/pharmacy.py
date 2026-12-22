"""Pharmacy dispensary routes: view the queue and dispense prescriptions."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

import schemas
from auth import PHARMACY_ROLES, require_roles
from database import get_db
from models import InventoryItem, Prescription, User, utcnow

router = APIRouter(prefix="/pharmacy", tags=["pharmacy"])

_VIEW = require_roles("super_admin", "admin", "doctor", "nurse", "pharmacist")
_DISPENSE = require_roles(*PHARMACY_ROLES)


def _resolve_inventory_item(
    db: Session, prescription: Prescription
) -> Optional[InventoryItem]:
    """Find the stock item backing a prescription (explicit link, else by name)."""
    if prescription.inventory_item_id is not None:
        return db.get(InventoryItem, prescription.inventory_item_id)
    return (
        db.query(InventoryItem)
        .filter(func.lower(InventoryItem.name) == prescription.medication_name.lower())
        .first()
    )


@router.get("/queue", response_model=List[schemas.PrescriptionOut])
def pharmacy_queue(
    status_filter: Optional[schemas.PrescriptionStatus] = Query(
        "pending", alias="status", description="Filter by dispense status"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_VIEW),
):
    """List prescriptions in the pharmacy queue (pending by default)."""
    query = db.query(Prescription)
    if status_filter is not None:
        query = query.filter(Prescription.status == status_filter)
    return query.order_by(Prescription.id).offset(skip).limit(limit).all()


@router.post("/dispense/{prescription_id}", response_model=schemas.DispenseResult)
def dispense_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_DISPENSE),
):
    """Dispense a pending prescription, decrementing stock automatically."""
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    if prescription.status == "dispensed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Prescription already dispensed"
        )

    quantity = prescription.quantity or 1
    item = _resolve_inventory_item(db, prescription)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"No inventory item linked to or matching "
                f"{prescription.medication_name!r}"
            ),
        )

    if item.quantity_in_stock < quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Insufficient stock for {item.name}: "
                f"{item.quantity_in_stock} available, {quantity} required"
            ),
        )

    item.quantity_in_stock -= quantity
    prescription.status = "dispensed"
    prescription.dispensed_by = current_user.id
    prescription.dispensed_at = utcnow()

    db.commit()
    db.refresh(prescription)
    db.refresh(item)

    return schemas.DispenseResult(
        prescription=prescription,
        inventory_item=item,
        remaining_stock=item.quantity_in_stock,
    )


@router.post("/verify/{prescription_id}", response_model=schemas.PrescriptionOut)
def verify_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_DISPENSE),
):
    """Pharmacist sign-off on a prescription before a TTO medication is issued.

    Stamps ``pharmacy_verified_at`` (idempotent) so a discharge prescription is
    visibly checked by the dispensary before the patient leaves.
    """
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    if prescription.pharmacy_verified_at is None:
        prescription.pharmacy_verified_at = utcnow()
        db.commit()
        db.refresh(prescription)
    return prescription
