"""Gateway callbacks: Flutterwave webhook + a local mock checkout.

These endpoints are intentionally *unauthenticated* — Flutterwave cannot present
a bearer token — so they are secured differently:

  * the webhook verifies the request signature in constant time, supporting both
    the v4 ``flutterwave-signature`` header (base64 HMAC-SHA256 of the raw body)
    and the v3 ``verif-hash`` header, against ``FLW_SECRET_HASH``; it then
    re-checks the amount/currency against our recorded payment, settles the
    invoice idempotently and writes an audit entry; and
  * the mock checkout only exists when no real secret key is configured.

The webhook is exposed at ``POST /payments/flutterwave/webhook`` (the original
path) and, as an alias, at ``POST /webhooks/flutterwave``.
"""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

import audit
import billing
import schemas
from database import get_db
from models import Invoice, Payment

router = APIRouter(prefix="/payments", tags=["payments"])
# Alias router so the gateway can also be pointed at ``/webhooks/flutterwave``.
webhook_router = APIRouter(prefix="/webhooks", tags=["payments"])

# Flutterwave event name for a completed charge (identical across v3 and v4).
_CHARGE_COMPLETED = "charge.completed"
# Terminal "money received" statuses: v3 says "successful", v4 says "succeeded".
_SUCCESS_STATUSES = {"successful", "succeeded"}
# Terminal failure statuses we record without settling the invoice.
_FAILURE_STATUSES = {"failed", "cancelled", "error"}


def _extract_reference(payload: dict, data: dict) -> Optional[str]:
    """Pull the merchant reference out of a v3 or v4 webhook payload."""
    for container in (data, payload):
        for key in ("tx_ref", "txRef", "reference"):
            value = container.get(key)
            if value:
                return str(value)
    return None


async def _process_flutterwave_webhook(
    request: Request, db: Session
) -> schemas.WebhookAckOut:
    """Verify, then idempotently settle, one Flutterwave webhook delivery."""
    # 1. Read the raw body BEFORE parsing so the signature is computed over the
    #    exact bytes Flutterwave signed (JSON re-serialisation would break it).
    raw_body = await request.body()

    signature = request.headers.get("flutterwave-signature")
    verif_hash = request.headers.get("verif-hash")

    # 2. Constant-time signature verification (v4 first, then v3).
    if not billing.verify_flutterwave_signature(raw_body, signature, verif_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    # 3. Only now is it safe to parse the payload.
    try:
        payload = json.loads(raw_body) if raw_body else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        )
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        )

    data = payload.get("data")
    data = data if isinstance(data, dict) else {}

    tx_ref = _extract_reference(payload, data)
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

    invoice = payment.invoice or db.get(Invoice, payment.invoice_id)

    # 4. Idempotency: an already-settled invoice is acknowledged without
    #    re-processing (and without raising), so gateway retries are harmless.
    if invoice is not None and invoice.status == "paid":
        return schemas.WebhookAckOut(
            status="success", message="Invoice already paid"
        )

    event_type = payload.get("event") or payload.get("type")
    if event_type != _CHARGE_COMPLETED:
        return schemas.WebhookAckOut(
            status="ignored", message=f"Ignoring event '{event_type}'"
        )

    # 5. Never trust the callback's amount/currency blindly.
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
    event_status = str(data.get("status") or payload.get("status") or "").lower()

    if event_status in _SUCCESS_STATUSES:
        billing.settle_payment(db, payment, status="successful", flw_tx_id=flw_id)
        if invoice is not None:
            audit.log_audit(
                db,
                None,
                audit.INVOICE_PAID,
                resource_type="invoice",
                resource_id=invoice.id,
                patient_id=invoice.patient_id,
                details={
                    "description": invoice.description,
                    "amount": float(invoice.amount),
                    "currency": invoice.currency,
                    "method": "flutterwave",
                    "tx_ref": tx_ref,
                },
                request=request,
                actor_name="Flutterwave Webhook",
            )
        return schemas.WebhookAckOut(
            status="success", message="Invoice marked as paid"
        )

    if event_status in _FAILURE_STATUSES:
        billing.settle_payment(db, payment, status="failed", flw_tx_id=flw_id)
        return schemas.WebhookAckOut(
            status="ignored", message=f"Payment status '{event_status}' recorded"
        )

    return schemas.WebhookAckOut(
        status="ignored", message=f"Ignoring event with status '{event_status}'"
    )


@router.post("/flutterwave/webhook", response_model=schemas.WebhookAckOut)
async def flutterwave_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    """Handle a Flutterwave ``charge.completed`` webhook (v3 and v4)."""
    return await _process_flutterwave_webhook(request, db)


@webhook_router.post("/flutterwave", response_model=schemas.WebhookAckOut)
async def flutterwave_webhook_alias(
    request: Request,
    db: Session = Depends(get_db),
):
    """Alias of :func:`flutterwave_webhook` at ``/webhooks/flutterwave``."""
    return await _process_flutterwave_webhook(request, db)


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
