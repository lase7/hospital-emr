"""Prescription CRUD routes (ePMA with allergy + drug-interaction safeguards)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import audit
import schemas
from auth import CARE_TEAM_ROLES, CLINICAL_ROLES, MANAGE_ROLES, require_roles
from clinical_safety import check_allergy_conflict
from database import get_db
from drug_interactions import check_drug_interactions, summarize
from models import Encounter, InventoryItem, Prescription, User

router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])

_READ = require_roles(*CARE_TEAM_ROLES)
_WRITE = require_roles(*CLINICAL_ROLES)
_MANAGE = require_roles(*MANAGE_ROLES)


def _active_prescriptions(db: Session, patient_id: int) -> List[Prescription]:
    """Every prescription across a patient's encounters (the "active" list).

    The DDI engine screens a newly prescribed medication against these, so a
    high-risk pair is caught no matter which encounter the existing medication
    was prescribed in.
    """
    return (
        db.query(Prescription)
        .join(Encounter, Prescription.encounter_id == Encounter.id)
        .filter(Encounter.patient_id == patient_id)
        .all()
    )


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
    current_user: User = Depends(_WRITE),
):
    """Prescribe a medication for an encounter.

    Two clinical-safety guards run before the prescription is committed:

    * **Allergy** — if a recorded allergy conflicts with (or cross-reacts with)
      the medication the request is rejected with ``409 Conflict`` unless the
      caller sets ``override_allergy_warning=true``.
    * **Drug-drug interaction (DDI)** — the medication is screened against the
      patient's active prescriptions. A high-risk pair is rejected with
      ``409 Conflict`` (``detail.interactions``) unless the caller sets
      ``override_ddi=true`` *and* supplies a justification of at least 5
      characters in ``override_ddi_reason`` (which is stored and audited).
    """
    encounter = db.get(Encounter, payload.encounter_id)
    if encounter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")

    if payload.inventory_item_id is not None and db.get(
        InventoryItem, payload.inventory_item_id
    ) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found"
        )

    patient = encounter.patient

    # --- Allergy safety guard -------------------------------------------- #
    if not payload.override_allergy_warning:
        conflict = check_allergy_conflict(
            patient.allergies if patient is not None else None,
            payload.medication_name,
        )
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "allergy_conflict",
                    "message": conflict["message"],
                    "conflict": conflict,
                },
            )

    # --- Drug-drug interaction guard ------------------------------------- #
    interactions = check_drug_interactions(
        payload.medication_name,
        _active_prescriptions(db, encounter.patient_id),
    )
    override_reason = (payload.override_ddi_reason or "").strip()
    ddi_overridden = bool(interactions) and payload.override_ddi and len(override_reason) >= 5
    if interactions and not ddi_overridden:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "drug_interaction",
                "message": summarize(interactions),
                "interactions": interactions,
            },
        )

    prescription = Prescription(
        **payload.model_dump(
            exclude={"override_allergy_warning", "override_ddi", "override_ddi_reason"}
        )
    )
    if ddi_overridden:
        prescription.ddi_override_reason = override_reason
    db.add(prescription)
    db.commit()
    db.refresh(prescription)

    # Record the (audited) clinical decision to prescribe despite the warning.
    if interactions:
        audit.log_audit_event(
            db,
            current_user,
            audit.OVERRIDE_DDI_WARNING,
            target_type="prescription",
            target_id=prescription.id,
            patient_id=encounter.patient_id,
            details={
                "reason": prescription.ddi_override_reason,
                "interactions": [
                    {
                        "severity": item["severity"],
                        "interaction": item["interaction"],
                        "interacting_medication": item["interacting_medication"],
                    }
                    for item in interactions
                ],
            },
        )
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
