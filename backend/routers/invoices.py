"""Staff billing routes: raise invoices and settle cash/offline payments.

Every endpoint here is staff-scoped (``BILLING_ROLES``: super_admin, doctor,
nurse or pharmacist). The patient-facing counterpart lives in
``routers/portal.py`` under ``/portal/invoices`` and reads the *same* table, so
an invoice raised at the billing desk shows up in that patient's portal
immediately, ready to be settled via Flutterwave.

Settling an invoice by hand (cash / transfer at the desk) is deliberately
narrower than raising one: only ``super_admin`` (and the legacy ``admin``
alias) may call ``PATCH /invoices/{id}/mark-paid``.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

import audit
import schemas
from auth import BILLING_ROLES, BILLING_SETTLE_ROLES, require_roles
from database import get_db
from models import Invoice, Patient, User, utcnow
from scoping import assigned_patient_ids, scoped_to_user

router = APIRouter(prefix="/invoices", tags=["invoices"])

_BILLING = require_roles(*BILLING_ROLES)
_SETTLE = require_roles(*BILLING_SETTLE_ROLES)


@router.post(
    "",
    response_model=schemas.StaffInvoiceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Raise a new unpaid invoice for a patient",
)
def create_invoice(
    payload: schemas.InvoiceCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_BILLING),
):
    """Create an **unpaid** invoice so the patient can pay it in their portal."""
    patient = db.get(Patient, payload.patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )

    invoice = Invoice(
        patient_id=patient.id,
        description=payload.description,
        amount=payload.amount,
        currency=payload.currency,
        status="unpaid",
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)

    audit.log_audit(
        db,
        current_user,
        audit.INVOICE_CREATED,
        resource_type="invoice",
        resource_id=invoice.id,
        patient_id=patient.id,
        details={
            "description": invoice.description,
            "amount": float(invoice.amount),
            "currency": invoice.currency,
        },
        request=request,
    )
    return invoice


@router.get(
    "",
    response_model=List[schemas.StaffInvoiceOut],
    summary="List hospital invoices, optionally filtered",
)
def list_invoices(
    patient_id: Optional[int] = Query(None, description="Only this patient's invoices"),
    status_filter: Optional[schemas.InvoiceStatus] = Query(
        None, alias="status", description="Filter by payment status"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(_BILLING),
):
    """List every invoice raised in the hospital (newest first)."""
    query = db.query(Invoice)
    if patient_id is not None:
        query = query.filter(Invoice.patient_id == patient_id)
    if status_filter is not None:
        query = query.filter(Invoice.status == status_filter)
    if scoped_to_user(current_user):
        query = query.filter(Invoice.patient_id.in_(assigned_patient_ids(current_user)))
    return (
        query.order_by(Invoice.created_at.desc(), Invoice.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.patch(
    "/{invoice_id}/mark-paid",
    response_model=schemas.StaffInvoiceOut,
    summary="Mark a cash/offline payment as received (super admin only)",
)
def mark_invoice_paid(
    invoice_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_SETTLE),
):
    """Settle an invoice paid in cash (or by bank transfer) at the desk."""
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
        )
    if invoice.status == "paid":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invoice has already been paid",
        )

    invoice.status = "paid"
    invoice.paid_at = utcnow()
    db.commit()
    db.refresh(invoice)

    audit.log_audit(
        db,
        current_user,
        audit.INVOICE_PAID,
        resource_type="invoice",
        resource_id=invoice.id,
        patient_id=invoice.patient_id,
        details={
            "description": invoice.description,
            "amount": float(invoice.amount),
            "currency": invoice.currency,
            "method": "cash/offline",
        },
        request=request,
    )
    return invoice
