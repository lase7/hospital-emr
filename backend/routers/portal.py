"""Patient self-service portal routes (strictly self-scoped).

Every endpoint here:
  * requires an authenticated user with ``role == "patient"`` (``require_patient``);
  * resolves the caller's own linked ``Patient`` record; and
  * scopes all queries to that record, so one patient can never read or modify
    another patient's data (cross-patient access yields 403 at the role gate or
    404 at the ownership check).
"""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import require_patient
from database import get_db
from models import (
    Appointment,
    Encounter,
    LabOrder,
    Patient,
    Prescription,
    User,
    Vitals,
)

router = APIRouter(prefix="/portal", tags=["portal"])


def _to_naive_utc(value: datetime) -> datetime:
    """Normalise an incoming datetime to naive UTC (how we store timestamps)."""
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _linked_patient(db: Session, current_user: User) -> Patient:
    """Return the Patient record bound to the signed-in user, else 404."""
    patient = (
        db.query(Patient).filter(Patient.user_id == current_user.id).first()
    )
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No patient record is linked to this account",
        )
    return patient


@router.get("/profile", response_model=schemas.PortalProfileOut)
def get_my_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Return the signed-in patient's own demographic record."""
    return _linked_patient(db, current_user)


@router.get("/encounters", response_model=List[schemas.PortalEncounterOut])
def list_my_encounters(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the patient's own encounters (staff-only notes are omitted)."""
    patient = _linked_patient(db, current_user)
    return (
        db.query(Encounter)
        .filter(Encounter.patient_id == patient.id)
        .order_by(Encounter.visit_date.desc())
        .all()
    )


@router.get("/encounters/{encounter_id}", response_model=schemas.PortalEncounterOut)
def get_my_encounter(
    encounter_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Fetch one of the patient's own encounters (404 for anyone else's)."""
    patient = _linked_patient(db, current_user)
    encounter = db.get(Encounter, encounter_id)
    if encounter is None or encounter.patient_id != patient.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found"
        )
    return encounter


@router.get("/vitals", response_model=List[schemas.PortalVitalsOut])
def list_my_vitals(
    encounter_id: Optional[int] = Query(None, description="Filter by encounter"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List vitals recorded during the patient's own encounters."""
    patient = _linked_patient(db, current_user)
    query = (
        db.query(Vitals)
        .join(Encounter, Vitals.encounter_id == Encounter.id)
        .filter(Encounter.patient_id == patient.id)
    )
    if encounter_id is not None:
        query = query.filter(Vitals.encounter_id == encounter_id)
    return query.order_by(Vitals.recorded_at.desc()).all()


@router.get("/lab-results", response_model=List[schemas.PortalLabResultOut])
def list_my_lab_results(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the patient's own *completed* lab results (pending ones are hidden)."""
    patient = _linked_patient(db, current_user)
    return (
        db.query(LabOrder)
        .filter(
            LabOrder.patient_id == patient.id,
            LabOrder.status == "completed",
        )
        .order_by(LabOrder.id.desc())
        .all()
    )


@router.get("/prescriptions", response_model=List[schemas.PortalPrescriptionOut])
def list_my_prescriptions(
    encounter_id: Optional[int] = Query(None, description="Filter by encounter"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List medications prescribed to the patient across their encounters."""
    patient = _linked_patient(db, current_user)
    query = (
        db.query(Prescription)
        .join(Encounter, Prescription.encounter_id == Encounter.id)
        .filter(Encounter.patient_id == patient.id)
    )
    if encounter_id is not None:
        query = query.filter(Prescription.encounter_id == encounter_id)
    return query.order_by(Prescription.id.desc()).all()


# --------------------------------------------------------------------------- #
# Appointments
# --------------------------------------------------------------------------- #
@router.get("/doctors", response_model=List[schemas.DoctorOptionOut])
def list_available_doctors(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List active doctors a patient can book with."""
    return (
        db.query(User)
        .filter(User.role == "doctor", User.is_active.is_(True))
        .order_by(User.full_name)
        .all()
    )


@router.get("/appointments", response_model=List[schemas.PortalAppointmentOut])
def list_my_appointments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the signed-in patient's own appointments, soonest last."""
    patient = _linked_patient(db, current_user)
    return (
        db.query(Appointment)
        .filter(Appointment.patient_id == patient.id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )


@router.post(
    "/appointments",
    response_model=schemas.PortalAppointmentOut,
    status_code=status.HTTP_201_CREATED,
)
def book_appointment(
    payload: schemas.PortalAppointmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Book a new appointment for the signed-in patient."""
    patient = _linked_patient(db, current_user)
    doctor = db.get(User, payload.doctor_id)
    if doctor is None or doctor.role != "doctor" or not doctor.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected doctor is not available",
        )
    appointment = Appointment(
        patient_id=patient.id,
        doctor_id=doctor.id,
        scheduled_at=_to_naive_utc(payload.scheduled_at),
        reason=payload.reason,
        status="scheduled",
    )
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return appointment


@router.patch(
    "/appointments/{appointment_id}/cancel",
    response_model=schemas.PortalAppointmentOut,
)
def cancel_my_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Cancel one of the patient's own *scheduled* appointments (404 if not theirs)."""
    patient = _linked_patient(db, current_user)
    appointment = db.get(Appointment, appointment_id)
    if appointment is None or appointment.patient_id != patient.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found"
        )
    if appointment.status != "scheduled":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only scheduled appointments can be cancelled (currently {appointment.status}).",
        )
    appointment.status = "cancelled"
    db.commit()
    db.refresh(appointment)
    return appointment
