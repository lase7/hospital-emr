"""Staff-facing appointment endpoints (read-only, across all patients)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import schemas
from auth import CARE_TEAM_ROLES, require_roles
from database import get_db
from models import Appointment, User
from scoping import scoped_to_user

router = APIRouter(prefix="/appointments", tags=["appointments"])

_care_team = require_roles(*CARE_TEAM_ROLES)


@router.get("/", response_model=List[schemas.AppointmentOut])
def list_appointments(
    patient_id: Optional[int] = Query(None),
    doctor_id: Optional[int] = Query(None),
    status_filter: Optional[schemas.AppointmentStatus] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(_care_team),
):
    """List appointments, filtered. A physician sees only their own bookings."""
    query = db.query(Appointment)
    if scoped_to_user(current_user):
        query = query.filter(Appointment.doctor_id == current_user.id)
    if patient_id is not None:
        query = query.filter(Appointment.patient_id == patient_id)
    if doctor_id is not None:
        query = query.filter(Appointment.doctor_id == doctor_id)
    if status_filter is not None:
        query = query.filter(Appointment.status == status_filter)
    return query.order_by(Appointment.scheduled_at.desc()).all()


@router.get("/{appointment_id}", response_model=schemas.AppointmentOut)
def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_care_team),
):
    """Fetch a single appointment by id."""
    appointment = db.get(Appointment, appointment_id)
    if appointment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found"
        )
    if scoped_to_user(current_user) and appointment.doctor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this appointment",
        )
    return appointment
