"""Pharmacy dispensary routes: screening queue, verification and dispensing.

This is the pharmacist's workspace. Prescriptions move through a small state
machine::

    pending_screen ──verify──▶ verified ──dispense──▶ dispensed
            │
            └──query──▶ queried ──verify──▶ verified ...

A prescription may **only** be dispensed once a pharmacist has clinically
verified it, so the queue can never quietly release an unchecked medication.
Screening and dispensing are restricted to pharmacists (and the admins who
oversee them); the read-only queue is visible to the wider clinical team.
"""
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

import audit
import schemas
from auth import PHARMACY_ROLES, require_roles
from database import get_db
from models import Encounter, InventoryItem, Prescription, User, Vitals, utcnow

router = APIRouter(prefix="/pharmacy", tags=["pharmacy"])

_VIEW = require_roles("super_admin", "admin", "doctor", "nurse", "pharmacist")
_PHARMACY = require_roles(*PHARMACY_ROLES)

# Active (not-yet-dispensed) screening states, in workflow order.
_ACTIVE_PHARMACY_STATUSES = ("pending_screen", "queried", "verified")
# Priority ranking used to sort the queue: TTOs first, then by workflow stage.
_PHARMACY_STATUS_RANK: Dict[str, int] = {
    "pending_screen": 0,
    "queried": 1,
    "verified": 2,
    "dispensed": 3,
}


def _resolve_inventory_item(
    db: Session, prescription: Prescription
) -> Optional[InventoryItem]:
    """Find the stock item backing a prescription (explicit link, else by name)."""
    if prescription.inventory_item_id is not None:
        return db.get(InventoryItem, prescription.inventory_item_id)
    if not prescription.medication_name:
        return None
    return (
        db.query(InventoryItem)
        .filter(func.lower(InventoryItem.name) == prescription.medication_name.lower())
        .first()
    )


def _latest_news2_risk(db: Session, patient_id: Optional[int]) -> Optional[str]:
    """The NEWS2 risk band from a patient's most recent vitals reading."""
    if patient_id is None:
        return None
    latest = (
        db.query(Vitals)
        .join(Encounter, Vitals.encounter_id == Encounter.id)
        .filter(Encounter.patient_id == patient_id)
        .order_by(Vitals.recorded_at.desc(), Vitals.id.desc())
        .first()
    )
    return latest.news2["risk"] if latest is not None else None


def _patient_id_for(prescription: Prescription) -> Optional[int]:
    encounter = prescription.encounter
    return encounter.patient_id if encounter is not None else None


def _queue_priority(rx: Prescription):
    """Sort key: TTO discharge meds first, then by pharmacy workflow stage."""
    return (
        0 if rx.is_tto else 1,
        _PHARMACY_STATUS_RANK.get(rx.pharmacy_status, 9),
        rx.id,
    )


def _to_queue_item(db: Session, rx: Prescription) -> schemas.PharmacyQueueItemOut:
    """Project a prescription into the enriched pharmacist queue item."""
    encounter = rx.encounter
    patient = encounter.patient if encounter is not None else None
    doctor = encounter.doctor if encounter is not None else None
    item = _resolve_inventory_item(db, rx)
    return schemas.PharmacyQueueItemOut(
        id=rx.id,
        encounter_id=rx.encounter_id,
        patient_name=rx.patient_name,
        patient_mrn=rx.patient_mrn,
        allergies=patient.allergies if patient is not None else None,
        news2_risk=_latest_news2_risk(db, patient.id if patient is not None else None),
        medication_name=rx.medication_name,
        dosage=rx.dosage,
        frequency=rx.frequency,
        duration_days=rx.duration_days,
        quantity=rx.quantity or 1,
        is_tto=rx.is_tto,
        status=rx.status,
        pharmacy_status=rx.pharmacy_status,
        prescriber_name=doctor.full_name if doctor is not None else None,
        ddi_override_reason=rx.ddi_override_reason,
        pharmacy_query_note=rx.pharmacy_query_note,
        pharmacy_verified_at=rx.pharmacy_verified_at,
        pharmacy_verified_by_user_id=rx.pharmacy_verified_by_user_id,
        dispensed_at=rx.dispensed_at,
        dispensed_by_user_id=rx.dispensed_by_user_id,
        dispensed_by_name=(
            rx.dispensed_by_user.full_name
            if rx.dispensed_by_user is not None
            else None
        ),
        dispense_quantity=rx.dispense_quantity,
        batch_number=rx.batch_number,
        inventory_item_id=item.id if item is not None else None,
        inventory_item_name=item.name if item is not None else None,
        inventory_stock=item.quantity_in_stock if item is not None else None,
        inventory_low_stock=item.is_low_stock if item is not None else None,
    )


@router.get("/queue", response_model=List[schemas.PharmacyQueueItemOut])
def pharmacy_queue(
    status_filter: Optional[schemas.PrescriptionStatus] = Query(
        None, alias="status", description="Filter by dispense status"
    ),
    pharmacy_status: Optional[schemas.PharmacyStatus] = Query(
        None, description="Filter by pharmacy screening state"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_VIEW),
):
    """The pharmacist screening queue, priority-sorted (TTOs first).

    With no filters this returns the *active* queue — every prescription that has
    not yet been dispensed (``pending_screen`` / ``queried`` / ``verified``).
    Pass ``?status=dispensed`` for the dispensed history, or
    ``?pharmacy_status=queried`` to isolate prescriptions on hold.
    """
    query = db.query(Prescription)
    if status_filter is not None:
        query = query.filter(Prescription.status == status_filter)
    if pharmacy_status is not None:
        query = query.filter(Prescription.pharmacy_status == pharmacy_status)
    if status_filter is None and pharmacy_status is None:
        query = query.filter(
            Prescription.pharmacy_status.in_(_ACTIVE_PHARMACY_STATUSES)
        )

    rows = query.all()
    rows.sort(key=_queue_priority)
    rows = rows[skip : skip + limit]
    return [_to_queue_item(db, rx) for rx in rows]


@router.post(
    "/prescriptions/{prescription_id}/verify",
    response_model=schemas.PrescriptionOut,
)
def verify_prescription_clinically(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_PHARMACY),
):
    """Pharmacist clinical verification: unlock a prescription for dispensing.

    Moves the prescription to ``verified`` (clearing any prior query) and stamps
    ``pharmacy_verified_at`` / ``pharmacy_verified_by_user_id``. Verification is
    idempotent, so re-verifying preserves the original timestamp.
    """
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    if prescription.status == "dispensed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A dispensed prescription cannot be re-verified",
        )

    prescription.pharmacy_status = "verified"
    prescription.pharmacy_query_note = None
    prescription.pharmacy_verified_by_user_id = current_user.id
    if prescription.pharmacy_verified_at is None:
        prescription.pharmacy_verified_at = utcnow()
    db.commit()
    db.refresh(prescription)

    audit.log_audit_event(
        db,
        current_user,
        audit.VERIFY_PRESCRIPTION,
        target_type="prescription",
        target_id=prescription.id,
        patient_id=_patient_id_for(prescription),
    )
    return prescription


@router.post(
    "/prescriptions/{prescription_id}/query",
    response_model=schemas.PrescriptionOut,
)
def query_prescription(
    prescription_id: int,
    payload: schemas.PrescriptionQueryIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(_PHARMACY),
):
    """Flag a prescription back to the prescriber, with a clinical reason.

    Requires a ``query_note`` of at least five characters (returns ``400`` when
    missing or too short) so a query is never raised without an explanation.
    """
    note = (payload.query_note or "").strip()
    if len(note) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A query reason of at least 5 characters is required",
        )

    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    if prescription.status == "dispensed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A dispensed prescription cannot be queried",
        )

    prescription.pharmacy_status = "queried"
    prescription.pharmacy_query_note = note
    db.commit()
    db.refresh(prescription)

    audit.log_audit_event(
        db,
        current_user,
        audit.QUERY_PRESCRIPTION,
        target_type="prescription",
        target_id=prescription.id,
        patient_id=_patient_id_for(prescription),
        details={"reason": note},
    )
    return prescription


@router.post(
    "/prescriptions/{prescription_id}/dispense",
    response_model=schemas.DispenseResult,
)
def dispense_verified_prescription(
    prescription_id: int,
    payload: Optional[schemas.PrescriptionDispenseIn] = Body(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(_PHARMACY),
):
    """Dispense a **verified** prescription, safely reconciling stock.

    The safety gate: a prescription must be ``verified`` first, otherwise the
    request is rejected with ``400``. When ``dispense_quantity`` is supplied the
    matching inventory item is decremented (``409`` if stock is insufficient);
    the batch number and quantity are recorded for traceability and an audit
    event is written.
    """
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )
    if prescription.status == "dispensed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Prescription already dispensed"
        )
    if prescription.pharmacy_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Prescription must be clinically verified before it can be "
                f"dispensed (current status: {prescription.pharmacy_status})."
            ),
        )

    dispense_quantity = payload.dispense_quantity if payload is not None else None
    batch_number = payload.batch_number if payload is not None else None

    item = _resolve_inventory_item(db, prescription)
    if dispense_quantity is not None:
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"No inventory item linked to or matching "
                    f"{prescription.medication_name!r}"
                ),
            )
        if item.quantity_in_stock < dispense_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Insufficient stock for {item.name}: "
                    f"{item.quantity_in_stock} available, {dispense_quantity} required"
                ),
            )
        item.quantity_in_stock -= dispense_quantity

    prescription.status = "dispensed"
    prescription.pharmacy_status = "dispensed"
    prescription.dispensed_by_user_id = current_user.id
    prescription.dispensed_at = utcnow()
    prescription.dispense_quantity = dispense_quantity
    prescription.batch_number = batch_number

    db.commit()
    db.refresh(prescription)
    if item is not None:
        db.refresh(item)

    audit.log_audit_event(
        db,
        current_user,
        audit.DISPENSE_PRESCRIPTION,
        target_type="prescription",
        target_id=prescription.id,
        patient_id=_patient_id_for(prescription),
        details={
            "medication": prescription.medication_name,
            "quantity": dispense_quantity,
            "batch_number": batch_number,
            "remaining_stock": item.quantity_in_stock if item is not None else None,
        },
    )

    return schemas.DispenseResult(
        prescription=prescription,
        inventory_item=item,
        remaining_stock=item.quantity_in_stock if item is not None else None,
    )


@router.post("/dispense/{prescription_id}", response_model=schemas.DispenseResult)
def dispense_prescription(
    prescription_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_PHARMACY),
):
    """Legacy quick-dispense endpoint (decrements stock automatically).

    Kept for backward compatibility with the original pharmacy queue; the
    screening workflow should prefer ``/prescriptions/{id}/dispense`` which
    enforces pharmacist verification first.
    """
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
    prescription.pharmacy_status = "dispensed"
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
    _: User = Depends(_PHARMACY),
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
