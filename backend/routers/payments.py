"""Gateway callbacks: Flutterwave webhook + a local mock checkout.

These endpoints are intentionally *unauthenticated* — Flutterwave cannot present
a bearer token — so they are secured differently:

  * the webhook validates the ``verif-hash`` header against ``FLW_WEBHOOK_HASH``
    and re-checks the amount/currency against our recorded payment; and
  * the mock checkout only exists when no real secret key is configured.
"""
from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

import billing
import schemas
from database import get_db
from models import Payment

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/flutterwave/webhook", response_model=schemas.WebhookAckOut)
def flutterwave_webhook(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
    verif_hash: Optional[str] = Header(None, alias="verif-hash"),
):
    """Handle a Flutterwave ``charge.completed`` webhook.

    Verifies the signature, validates the amount/currency against the invoice,
    then settles the payment (marking the invoice paid on success).
    """
    if not billing.verify_webhook_signature(verif_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    data = payload.get("data") or {}
    tx_ref = data.get("tx_ref")
    if not tx_ref:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Missing tx_ref"
        )

    payment = db.query(Payment).filter(Payment.tx_ref == tx_ref).first()
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unknown transaction reference",
        )

    if not billing.amount_matches(payment.amount, data.get("amount")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook amount does not match the invoice",
        )

    currency = str(data.get("currency") or "").upper()
    if currency and currency != payment.currency.upper():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook currency does not match the invoice",
        )

    flw_id = data.get("id")
    event_status = str(data.get("status", "")).lower()

    if event_status == "successful":
        billing.settle_payment(
            db, payment, status="successful", flw_tx_id=flw_id
        )
        return schemas.WebhookAckOut(
            status="success", message="Invoice marked as paid"
        )

    if event_status in {"failed", "cancelled"}:
        billing.settle_payment(db, payment, status="failed", flw_tx_id=flw_id)
        return schemas.WebhookAckOut(
            status="ignored", message=f"Payment status '{event_status}' recorded"
        )

    return schemas.WebhookAckOut(
        status="ignored", message=f"Ignoring event with status '{event_status}'"
    )


@router.get("/mock-checkout/{tx_ref}", include_in_schema=False)
def mock_checkout(
    tx_ref: str,
    db: Session = Depends(get_db),
):
    """Simulate a successful hosted checkout, then bounce back to the portal.

    Only available when ``FLW_SECRET_KEY`` is unset, so it can never be used to
    settle a real deployment's invoices.
    """
    if billing.is_configured():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mock checkout is disabled when Flutterwave is configured",
        )

    payment = db.query(Payment).filter(Payment.tx_ref == tx_ref).first()
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unknown transaction reference",
        )

    if payment.status == "pending":
        billing.settle_payment(
            db, payment, status="successful", flw_tx_id=f"mock-{payment.id}"
        )

    target = billing.redirect_url()
    separator = "&" if "?" in target else "?"
    return RedirectResponse(
        url=f"{target}{separator}tx_ref={tx_ref}&status=successful",
        status_code=status.HTTP_303_SEE_OTHER,
    )
