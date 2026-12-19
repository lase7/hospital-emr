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

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

import audit
import billing
import fhir
import schemas
from auth import require_patient
from database import get_db
from models import (
    Appointment,
    Encounter,
    Invoice,
    LabOrder,
    Patient,
    Payment,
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


# --------------------------------------------------------------------------- #
# Billing & payments (Phase 4)
# --------------------------------------------------------------------------- #
@router.get("/invoices", response_model=List[schemas.PortalInvoiceOut])
def list_my_invoices(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """List the signed-in patient's own invoices (newest first)."""
    patient = _linked_patient(db, current_user)
    return (
        db.query(Invoice)
        .filter(Invoice.patient_id == patient.id)
        .order_by(Invoice.created_at.desc(), Invoice.id.desc())
        .all()
    )


@router.post(
    "/invoices/{invoice_id}/pay",
    response_model=schemas.InvoiceCheckoutOut,
    status_code=status.HTTP_201_CREATED,
)
def pay_my_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Initiate a Flutterwave Standard checkout for one of the patient's invoices.

    Creates a ``pending`` Payment and returns the hosted ``checkout_url`` plus
    the ``tx_ref`` the client can poll. Falls back to a local mock checkout when
    ``FLW_SECRET_KEY`` is not configured.
    """
    patient = _linked_patient(db, current_user)
    invoice = db.get(Invoice, invoice_id)
    if invoice is None or invoice.patient_id != patient.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
        )
    if invoice.status == "paid":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invoice has already been paid",
        )

    tx_ref = billing.generate_tx_ref(invoice.id)
    payment = Payment(
        invoice_id=invoice.id,
        gateway="flutterwave",
        tx_ref=tx_ref,
        amount=invoice.amount,
        currency=invoice.currency,
        status="pending",
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    try:
        charge = billing.initiate_charge(
            tx_ref=tx_ref,
            amount=invoice.amount,
            currency=invoice.currency,
            email=current_user.email,
            name=f"{patient.first_name} {patient.last_name}".strip(),
            title=invoice.description,
        )
    except Exception as exc:  # pragma: no cover - network failure path
        payment.status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to start the payment with Flutterwave",
        ) from exc

    return schemas.InvoiceCheckoutOut(
        invoice_id=invoice.id,
        tx_ref=tx_ref,
        checkout_url=charge["checkout_url"],
        amount=invoice.amount,
        currency=invoice.currency,
        status="pending",
        mode=charge["mode"],
    )


@router.get("/payments/{tx_ref}", response_model=schemas.PaymentStatusOut)
def verify_my_payment(
    tx_ref: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Poll a payment's status.

    When Flutterwave is configured the gateway is queried directly and a
    successful transaction settles the invoice; otherwise the locally-recorded
    status is returned (mock mode).
    """
    patient = _linked_patient(db, current_user)
    payment = (
        db.query(Payment)
        .join(Invoice, Payment.invoice_id == Invoice.id)
        .filter(Payment.tx_ref == tx_ref, Invoice.patient_id == patient.id)
        .first()
    )
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )

    remote = billing.verify_transaction(tx_ref)
    if remote is not None:
        remote_status = str(remote.get("status", "")).lower()
        flw_id = remote.get("id")
        if remote_status == "successful":
            billing.settle_payment(
                db, payment, status="successful", flw_tx_id=flw_id
            )
        elif remote_status in {"failed", "cancelled", "error"}:
            billing.settle_payment(db, payment, status="failed", flw_tx_id=flw_id)

    invoice = payment.invoice or db.get(Invoice, payment.invoice_id)
    return schemas.PaymentStatusOut(
        tx_ref=payment.tx_ref,
        invoice_id=payment.invoice_id,
        amount=payment.amount,
        currency=payment.currency,
        status=payment.status,
        invoice_status=invoice.status if invoice is not None else "unpaid",
        flutterwave_tx_id=payment.flutterwave_tx_id,
    )


# --------------------------------------------------------------------------- #
# Portable health record (FHIR R4 export)
#
# Critical ethics rule: the patient-facing bundle is hard-filtered — clinical
# notes marked ``is_confidential`` are omitted entirely and only laboratory
# results that staff have explicitly released (``released_to_patient_at``) are
# included. This filtering happens server-side; it is never left to the UI.
# --------------------------------------------------------------------------- #
@router.get("/fhir")
def export_my_fhir(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient),
):
    """Export the caller's own chart as a strictly filtered FHIR R4 Bundle."""
    patient = _linked_patient(db, current_user)
    bundle = fhir.build_patient_bundle(
        db,
        patient,
        include_confidential=False,
        only_released=True,
    )
    audit.log_audit_event(
        db,
        current_user,
        audit.EXPORT_FHIR,
        target_type="patient",
        target_id=patient.id,
        patient_id=patient.id,
        request=request,
        details={"format": "fhir-r4", "scope": "portal"},
    )
    return bundle
