"""eMAR — electronic Medication Administration Record routes.

Nurses record every dose they give, refuse, hold or miss against the
prescription it belongs to. The record is a clinical document, so the routes
here are clinical-role only (super admin / admin / doctor / nurse): a patient,
storekeeper, lab tech or pharmacist receives a ``403``.

Two guarantees are enforced:

  * **Ownership** — a dose can only be logged against a prescription that
    actually belongs to the patient in the URL (``400`` otherwise).
  * **Active prescriptions only** — a dose can only be logged against a
    prescription on an *open* encounter (``400`` otherwise); a course on a
    closed admission is no longer being administered.
  * **Reason required** — a ``refused`` or ``held`` dose must carry a clinical
    reason in ``notes`` (``400`` otherwise), so the audit trail always explains
    the omission.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

import audit
import schemas
from auth import CLINICAL_ROLES, require_roles
from database import get_db
from models import (
    Encounter,
    MedicationAdministration,
    Patient,
    Prescription,
    User,
    utcnow,
)

router = APIRouter(prefix="/patients", tags=["emar"])

_CLINICAL = require_roles(*CLINICAL_ROLES)

#: Statuses that withhold a scheduled dose, so a clinical reason is mandatory.
_REASON_REQUIRED = {"refused", "held"}

#: How much dose history to return per prescription on the read endpoint.
_HISTORY_LIMIT = 25


def _active_prescriptions(db: Session, patient_id: int) -> List[Prescription]:
    """Prescriptions currently being administered: those on an *open* encounter."""
    return (
        db.query(Prescription)
        .join(Encounter, Prescription.encounter_id == Encounter.id)
        .filter(
            Encounter.patient_id == patient_id,
            Encounter.status == "open",
        )
        .order_by(Prescription.id)
        .all()
    )


@router.get("/{patient_id}/emar", response_model=List[schemas.EmarEntryOut])
def get_patient_emar(
    patient_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_CLINICAL),
):
    """Active prescriptions for a patient, each with its recent dose history.

    Returns one :class:`schemas.EmarEntryOut` per active prescription carrying
    the prescription, its most recent administrations (newest first) and the
    timestamp / status of the last recorded dose.
    """
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )

    entries: List[schemas.EmarEntryOut] = []
    for rx in _active_prescriptions(db, patient_id):
        administrations = (
            db.query(MedicationAdministration)
            .filter(MedicationAdministration.prescription_id == rx.id)
            .order_by(
                MedicationAdministration.administered_at.desc(),
                MedicationAdministration.id.desc(),
            )
            .limit(_HISTORY_LIMIT)
            .all()
        )
        last = administrations[0] if administrations else None
        entries.append(
            schemas.EmarEntryOut(
                prescription=schemas.PrescriptionOut.model_validate(rx),
                administrations=[
                    schemas.MedicationAdministrationOut.model_validate(row)
                    for row in administrations
                ],
                last_administered_at=last.administered_at if last else None,
                last_status=last.status if last else None,
            )
        )
    return entries


@router.post(
    "/{patient_id}/emar",
    response_model=schemas.MedicationAdministrationOut,
    status_code=status.HTTP_201_CREATED,
)
def log_medication_administration(
    patient_id: int,
    payload: schemas.MedicationAdministrationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_CLINICAL),
):
    """Record one dose event (given / refused / held / missed) on the eMAR."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )

    prescription = db.get(Prescription, payload.prescription_id)
    if prescription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found"
        )

    encounter = prescription.encounter
    if encounter is None or encounter.patient_id != patient_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Prescription does not belong to this patient",
        )
    if encounter.status != "open":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Prescription is not active (encounter is not open)",
        )

    if payload.status in _REASON_REQUIRED and not payload.notes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A reason (notes) is required when a dose is refused or held",
        )

    administration = MedicationAdministration(
        prescription_id=prescription.id,
        patient_id=patient_id,
        administered_by_user_id=current_user.id,
        status=payload.status,
        dose_given=payload.dose_given,
        notes=payload.notes,
        administered_at=payload.administered_at or utcnow(),
    )
    db.add(administration)
    db.commit()
    db.refresh(administration)

    audit.log_audit_event(
        db,
        current_user,
        audit.LOG_EMAR_ADMINISTRATION,
        target_type="prescription",
        target_id=prescription.id,
        patient_id=patient_id,
        request=request,
        details={
            "medication_name": prescription.medication_name,
            "status": administration.status,
        },
    )
    return administration
