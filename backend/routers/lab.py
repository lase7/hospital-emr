"""Laboratory routes: order tests, track the queue, and enter results."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

import audit
import schemas
from auth import CARE_TEAM_ROLES, CLINICAL_ROLES, LAB_TECH_ROLES, require_roles
from database import get_db
from models import Encounter, LabOrder, Patient, User, utcnow

router = APIRouter(prefix="/lab", tags=["lab"])

_READ = require_roles(*CARE_TEAM_ROLES)        # view the lab queue
_ORDER = require_roles(*CLINICAL_ROLES)        # create / edit lab orders
_RESULT = require_roles(*LAB_TECH_ROLES)       # enter results & flag abnormal


@router.get("/", response_model=List[schemas.LabOrderOut])
def list_lab_orders(
    request: Request,
    status_filter: Optional[schemas.LabStatus] = Query(None, alias="status"),
    patient_id: Optional[int] = Query(None, description="Filter by patient"),
    encounter_id: Optional[int] = Query(None, description="Filter by encounter"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(_READ),
):
    """List lab orders, optionally filtered by status/patient/encounter."""
    query = db.query(LabOrder)
    if status_filter is not None:
        query = query.filter(LabOrder.status == status_filter)
    if patient_id is not None:
        query = query.filter(LabOrder.patient_id == patient_id)
    if encounter_id is not None:
        query = query.filter(LabOrder.encounter_id == encounter_id)
    results = query.order_by(LabOrder.id.desc()).offset(skip).limit(limit).all()
    # Viewing a specific patient's labs is a chart access event.
    if patient_id is not None:
        audit.log_audit_event(
            db,
            current_user,
            audit.VIEW_PATIENT_CHART,
            target_type="patient",
            target_id=patient_id,
            patient_id=patient_id,
            request=request,
        )
    return results


@router.post("/", response_model=schemas.LabOrderOut, status_code=status.HTTP_201_CREATED)
def create_lab_order(
    payload: schemas.LabOrderCreate,
    db: Session = Depends(get_db),
    _: User = Depends(_ORDER),
):
    """Order a new laboratory test for an encounter."""
    encounter = db.get(Encounter, payload.encounter_id)
    if encounter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found")

    patient_id = payload.patient_id or encounter.patient_id
    if db.get(Patient, patient_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    order = LabOrder(
        encounter_id=encounter.id,
        patient_id=patient_id,
        test_name=payload.test_name,
        reference_range=payload.reference_range,
        status="pending",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.get("/{lab_order_id}", response_model=schemas.LabOrderOut)
def get_lab_order(
    lab_order_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_READ),
):
    """Fetch a single lab order (records a VIEW_PATIENT_CHART audit event)."""
    order = db.get(LabOrder, lab_order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab order not found")
    audit.log_audit_event(
        db,
        current_user,
        audit.VIEW_PATIENT_CHART,
        target_type="lab_order",
        target_id=order.id,
        patient_id=order.patient_id,
        request=request,
    )
    return order


@router.put("/{lab_order_id}", response_model=schemas.LabOrderOut)
def update_lab_order(
    lab_order_id: int,
    payload: schemas.LabOrderUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(_ORDER),
):
    """Edit a pending lab order (test name / reference range)."""
    order = db.get(LabOrder, lab_order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab order not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(order, field, value)

    db.commit()
    db.refresh(order)
    return order


@router.post("/{lab_order_id}/complete", response_model=schemas.LabOrderOut)
def complete_lab_order(
    lab_order_id: int,
    payload: schemas.LabResultInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(_RESULT),
):
    """Record a result for a lab order and mark it completed (lab techs)."""
    order = db.get(LabOrder, lab_order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab order not found")
    if order.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Lab order already completed"
        )

    order.result_value = payload.result_value
    if payload.reference_range is not None:
        order.reference_range = payload.reference_range
    order.is_abnormal = payload.is_abnormal
    order.status = "completed"
    order.completed_by = current_user.id
    order.completed_at = utcnow()

    db.commit()
    db.refresh(order)
    return order


@router.post("/{lab_order_id}/release", response_model=schemas.LabOrderOut)
def release_lab_result(
    lab_order_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_RESULT),
):
    """Release a completed lab result to the patient (audited RELEASE_LAB_RESULT).

    Until a result is released its ``released_to_patient_at`` is null and it is
    withheld from the patient's FHIR export.
    """
    order = db.get(LabOrder, lab_order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab order not found")
    if order.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a completed lab result can be released",
        )

    if order.released_to_patient_at is None:
        order.released_to_patient_at = utcnow()
        db.commit()
        db.refresh(order)

    audit.log_audit_event(
        db,
        current_user,
        audit.RELEASE_LAB_RESULT,
        target_type="lab_order",
        target_id=order.id,
        patient_id=order.patient_id,
        request=request,
        details={"test_name": order.test_name},
    )
    return order
