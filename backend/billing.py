"""Flutterwave Standard-checkout integration for patient invoice payments.

The module is written to degrade gracefully: when ``FLW_SECRET_KEY`` is not set
(local development, CI, the pytest suite) charges are never sent to Flutterwave.
Instead a deterministic **mock** checkout URL is returned, pointing back at
``GET /payments/mock-checkout/{tx_ref}`` — a tiny endpoint that simulates a
successful hosted checkout so the whole flow can be exercised end-to-end
without real credentials.

Environment variables
---------------------
FLW_SECRET_KEY     Secret API key (``FLWSECK-...``). Enables live mode.
FLW_PUBLIC_KEY     Public API key (optional; echoed to clients for inline use).
FLW_SECRET_HASH    Shared secret configured in the Flutterwave dashboard, used
                   to verify the ``flutterwave-signature`` (v4) and
                   ``verif-hash`` (v3) headers on incoming webhooks. The legacy
                   ``FLW_WEBHOOK_HASH`` name is still honoured as a fallback.
ENV                Set to ``production`` to refuse unsigned webhooks when no
                   secret hash is configured (otherwise they are logged and
                   tolerated in local/dev environments).
FLW_BASE_URL       API base URL (default ``https://api.flutterwave.com/v3``).
FLW_BACKEND_URL    Public base URL of *this* API (used to build the mock link).
FLW_REDIRECT_URL   Where the browser returns after a payment is completed.

The environment is read lazily (on every call) so tests can toggle it with
``monkeypatch.setenv`` without re-importing the module.
"""
import base64
import hashlib
import hmac
import logging
import os
import secrets
from typing import Any, Dict, Optional

import httpx

from models import Invoice, Payment, utcnow

logger = logging.getLogger(__name__)

DEFAULT_API_BASE = "https://api.flutterwave.com/v3"
DEFAULT_BACKEND_URL = "http://localhost:8000"
DEFAULT_REDIRECT_URL = "http://localhost:5173/portal/billing"
# Amounts are compared with a small tolerance to absorb float rounding.
AMOUNT_TOLERANCE = 0.01


# --------------------------------------------------------------------------- #
# Configuration (read lazily so tests can override the environment)
# --------------------------------------------------------------------------- #
def secret_key() -> str:
    return os.getenv("FLW_SECRET_KEY", "").strip()


def public_key() -> str:
    return os.getenv("FLW_PUBLIC_KEY", "").strip()


def secret_hash() -> str:
    """The shared secret used to verify incoming webhook signatures.

    Flutterwave's v3/v4 documentation calls this the *secret hash* and exposes
    it as ``FLW_SECRET_HASH``. The legacy ``FLW_WEBHOOK_HASH`` name is still
    honoured as a fallback so existing deployments keep working.
    """
    return (
        os.getenv("FLW_SECRET_HASH") or os.getenv("FLW_WEBHOOK_HASH") or ""
    ).strip()


def webhook_hash() -> str:
    """Backwards-compatible alias for :func:`secret_hash`."""
    return secret_hash()


def is_production() -> bool:
    """True when running with ``ENV=production`` (case-insensitive)."""
    return os.getenv("ENV", "").strip().lower() == "production"


def api_base() -> str:
    return os.getenv("FLW_BASE_URL", DEFAULT_API_BASE).rstrip("/")


def backend_base() -> str:
    return os.getenv("FLW_BACKEND_URL", DEFAULT_BACKEND_URL).rstrip("/")


def redirect_url() -> str:
    return os.getenv("FLW_REDIRECT_URL", DEFAULT_REDIRECT_URL).strip()


def is_configured() -> bool:
    """True when a real Flutterwave secret key is available."""
    return bool(secret_key())


def _auth_headers() -> Dict[str, str]:
    return {"Authorization": f"Bearer {secret_key()}"}


# --------------------------------------------------------------------------- #
# References & webhook verification
# --------------------------------------------------------------------------- #
def generate_tx_ref(invoice_id: int) -> str:
    """A globally-unique, non-guessable reference for an invoice payment."""
    return f"EMR-{invoice_id}-{secrets.token_hex(8)}"


def verify_webhook_signature(provided: Optional[str]) -> bool:
    """Constant-time check of the ``verif-hash`` header.

    * With ``FLW_SECRET_HASH`` (or the legacy ``FLW_WEBHOOK_HASH``) set, the
      header must match exactly.
    * Without it, webhooks are only accepted when the gateway itself is
      unconfigured (pure local/dev mode); if a secret key *is* present we refuse
      unsigned callbacks rather than silently trusting them.
    """
    expected = secret_hash()
    if not expected:
        return not is_configured()
    if not provided:
        return False
    return hmac.compare_digest(provided, expected)


def expected_v4_signature(raw_body: bytes, secret: Optional[str] = None) -> str:
    """The Flutterwave **v4** signature: base64(HMAC-SHA256(secret, raw_body)).

    ``raw_body`` must be the exact bytes Flutterwave signed (i.e. the request
    body captured *before* any JSON parsing).
    """
    key = (secret if secret is not None else secret_hash()).encode("utf-8")
    digest = hmac.new(key, raw_body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


def verify_flutterwave_signature(
    raw_body: bytes,
    signature_header: Optional[str] = None,
    verif_hash_header: Optional[str] = None,
) -> bool:
    """Constant-time verification of a Flutterwave webhook signature.

    Supports both API generations:

    * **v4** — the ``flutterwave-signature`` header carries
      ``base64(HMAC-SHA256(FLW_SECRET_HASH, raw_body))``.
    * **v3** — the ``verif-hash`` header carries ``FLW_SECRET_HASH`` verbatim.

    The v4 header is checked first, then the v3 header; a webhook is accepted if
    *either* matches. When no secret hash is configured the callback is accepted
    only outside production (with a loud warning) and always rejected in
    production.
    """
    secret = secret_hash()

    if not secret:
        if is_production():
            logger.warning(
                "FLW_SECRET_HASH is not configured; rejecting Flutterwave "
                "webhook because ENV=production"
            )
            return False
        logger.warning(
            "FLW_SECRET_HASH is not configured; accepting an unsigned "
            "Flutterwave webhook because ENV != 'production'"
        )
        return True

    # v4: base64(HMAC-SHA256(secret, raw_body)) in `flutterwave-signature`.
    if signature_header:
        expected = expected_v4_signature(raw_body, secret)
        if hmac.compare_digest(signature_header, expected):
            return True

    # v3: the shared secret echoed verbatim in `verif-hash`.
    if verif_hash_header:
        if hmac.compare_digest(verif_hash_header, secret):
            return True

    return False


def amount_matches(expected: float, received: Any) -> bool:
    """True when a gateway-reported amount matches the invoice amount."""
    try:
        return abs(float(received) - float(expected)) <= AMOUNT_TOLERANCE
    except (TypeError, ValueError):
        return False


# --------------------------------------------------------------------------- #
# Flutterwave API calls
# --------------------------------------------------------------------------- #
def initiate_charge(
    *,
    tx_ref: str,
    amount: float,
    currency: str,
    email: str,
    name: str,
    title: str,
) -> Dict[str, Any]:
    """Create a Standard checkout charge and return ``{"mode", "checkout_url"}``."""
    if not is_configured():
        return {
            "mode": "mock",
            "checkout_url": f"{backend_base()}/payments/mock-checkout/{tx_ref}",
        }

    payload = {
        "tx_ref": tx_ref,
        "amount": round(float(amount), 2),
        "currency": currency,
        "redirect_url": redirect_url(),
        "payment_options": "card",
        "customer": {"email": email, "name": name},
        "customizations": {"title": title},
    }
    with httpx.Client(timeout=20) as client:
        response = client.post(
            f"{api_base()}/payments", json=payload, headers=_auth_headers()
        )
        response.raise_for_status()
        body = response.json()

    data = body.get("data") or {}
    link = data.get("link")
    if not link:
        raise RuntimeError(
            f"Flutterwave did not return a checkout link (status={body.get('status')!r})"
        )
    return {"mode": "live", "checkout_url": link}


def verify_transaction(tx_ref: str) -> Optional[Dict[str, Any]]:
    """Look up a transaction at Flutterwave by our ``tx_ref``.

    Returns ``None`` in mock mode (there is nothing remote to check), letting
    callers fall back to the locally-recorded payment status.
    """
    if not is_configured():
        return None

    with httpx.Client(timeout=20) as client:
        response = client.get(
            f"{api_base()}/transactions",
            params={"tx_ref": tx_ref},
            headers=_auth_headers(),
        )
        response.raise_for_status()
        body = response.json()

    data = body.get("data")
    if isinstance(data, list):
        return data[0] if data else None
    if isinstance(data, dict):
        return data or None
    return None


# --------------------------------------------------------------------------- #
# Persistence helper (shared by the webhook, the poll endpoint and mock mode)
# --------------------------------------------------------------------------- #
def settle_payment(
    db,
    payment: Payment,
    *,
    status: str,
    flw_tx_id: Optional[str] = None,
) -> Payment:
    """Record a terminal payment status, marking the invoice paid on success."""
    payment.status = status
    if flw_tx_id:
        payment.flutterwave_tx_id = str(flw_tx_id)
    payment.updated_at = utcnow()

    if status == "successful":
        invoice = payment.invoice or db.get(Invoice, payment.invoice_id)
        if invoice is not None and invoice.status != "paid":
            invoice.status = "paid"
            invoice.paid_at = utcnow()

    db.commit()
    db.refresh(payment)
    return payment
