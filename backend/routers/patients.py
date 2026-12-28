"""Patient CRUD + search routes."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Query as ORMQuery
from sqlalchemy.orm import Session

import audit
import fhir
import schemas
from auth import CARE_TEAM_ROLES, CLINICAL_ROLES, MANAGE_ROLES, require_roles
from database import get_db
from models import Patient, User

router = APIRouter(prefix="/patients", tags=["patients"])

_READ = require_roles(*CARE_TEAM_ROLES)
_CREATE = require_roles(*CLINICAL_ROLES)
_MANAGE = require_roles(*MANAGE_ROLES)


def _apply_search(query: ORMQuery, term: str) -> ORMQuery:
    """Filter patients by (partial) first name, last name, full name or MRN."""
    like = f"%{term.strip().lower()}%"
    return query.filter(
        or_(
            func.lower(Patient.first_name).like(like),
            func.lower(Patient.last_name).like(like),
            func.lower(Patient.mrn).like(like),
            func.lower(Patient.first_name + " " + Patient.last_name).like(like),
        )
    )


@router.get("/", response_model=List[schemas.PatientOut])
def list_patients(
    q: Optional[str] = Query(None, description="Optional name/MRN search term"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """List patients, optionally filtered by a search term."""
    query = db.query(Patient)
    if q:
        query = _apply_search(query, q)
    return (
        query.order_by(Patient.last_name, Patient.first_name).offset(skip).limit(limit).all()
    )


@router.get("/search", response_model=List[schemas.PatientOut])
def search_patients(
    q: str = Query(..., min_length=1, description="Name or MRN to search for"),
    db: Session = Depends(get_db),
    _: User = Depends(_READ),
):
    """Search patients by name (first/last/full) or MRN.

    Declared before ``/{patient_id}`` so the literal path wins the route match.
    """
    return (
        _apply_search(db.query(Patient), q)
        .order_by(Patient.last_name, Patient.first_name)
        .all()
    )


@router.post("/", response_model=schemas.PatientOut, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: schemas.PatientCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_CREATE),
):
    """Create a new patient."""
    if db.query(Patient).filter(Patient.mrn == payload.mrn).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Patient with MRN {payload.mrn!r} already exists",
        )

    patient = Patient(**payload.model_dump())
    db.add(patient)
    db.commit()
    db.refresh(patient)

    audit.log_audit(
        db,
        current_user,
        audit.PATIENT_CREATED,
        resource_type="patient",
        resource_id=patient.id,
        patient_id=patient.id,
        details={"mrn": patient.mrn, "name": f"{patient.first_name} {patient.last_name}"},
        request=request,
    )
    return patient


@router.get("/{patient_id}", response_model=schemas.PatientOut)
def get_patient(
    patient_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_READ),
):
    """Fetch a single patient by id (records a VIEW_PATIENT_CHART audit event)."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    audit.log_audit_event(
        db,
        current_user,
        audit.VIEW_PATIENT_CHART,
        target_type="patient",
        target_id=patient.id,
        patient_id=patient.id,
        request=request,
    )
    return patient


@router.get("/{patient_id}/fhir")
def export_patient_fhir(
    patient_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_READ),
):
    """Export the patient's full chart as a FHIR R4 collection Bundle (staff)."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    bundle = fhir.build_patient_bundle(db, patient)
    audit.log_audit_event(
        db,
        current_user,
        audit.EXPORT_FHIR,
        target_type="patient",
        target_id=patient.id,
        patient_id=patient.id,
        request=request,
        details={"format": "fhir-r4", "scope": "staff"},
    )
    return bundle


@router.put("/{patient_id}", response_model=schemas.PatientOut)
def update_patient(
    patient_id: int,
    payload: schemas.PatientUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_MANAGE),
):
    """Partially update a patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    updates = payload.model_dump(exclude_unset=True)
    if "mrn" in updates and updates["mrn"] != patient.mrn:
        clash = db.query(Patient).filter(Patient.mrn == updates["mrn"]).first()
        if clash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Patient with MRN {updates['mrn']!r} already exists",
            )

    for field, value in updates.items():
        setattr(patient, field, value)

    db.commit()
    db.refresh(patient)

    audit.log_audit(
        db,
        current_user,
        audit.PATIENT_UPDATED,
        resource_type="patient",
        resource_id=patient.id,
        patient_id=patient.id,
        details={"mrn": patient.mrn, "fields": sorted(updates.keys())},
        request=request,
    )
    return patient


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_patient(
    patient_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_MANAGE),
):
    """Delete a patient (and their encounters/vitals/prescriptions)."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    mrn = patient.mrn
    db.delete(patient)
    db.commit()

    audit.log_audit(
        db,
        current_user,
        audit.PATIENT_DELETED,
        resource_type="patient",
        resource_id=patient_id,
        details={"mrn": mrn},
        request=request,
    )
    return None
