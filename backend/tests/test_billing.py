"""Tests for patient billing & Flutterwave payments (Phase 4).

Covers: auth/role gates, self-scoped invoice listing, ownership isolation,
payment initiation (with the no-key mock fallback), polling, the mock checkout
flow, and webhook signature + amount/currency validation.
"""
import base64
import hashlib
import hmac
import json
from datetime import datetime

import pytest

import billing
import models

LIST_PATH = "/portal/invoices"


# --------------------------------------------------------------------------- #
# Fixtures & helpers
# --------------------------------------------------------------------------- #
@pytest.fixture(autouse=True)
def _clear_flw_env(monkeypatch):
    """Run every billing test in mock mode unless it opts into a key/hash."""
    monkeypatch.delenv("FLW_SECRET_KEY", raising=False)
    monkeypatch.delenv("FLW_WEBHOOK_HASH", raising=False)
    monkeypatch.delenv("FLW_SECRET_HASH", raising=False)
    monkeypatch.delenv("ENV", raising=False)


def _make_invoice(
    db_session,
    patient,
    *,
    description="General consultation",
    amount=15000.0,
    currency="NGN",
    status="unpaid",
    paid=False,
):
    invoice = models.Invoice(
        patient_id=patient.id,
        description=description,
        amount=amount,
        currency=currency,
        status=status,
        created_at=datetime(2030, 1, 1, 9, 0, 0),
        paid_at=datetime(2030, 1, 2, 9, 0, 0) if paid else None,
    )
    db_session.add(invoice)
    db_session.commit()
    db_session.refresh(invoice)
    return invoice


def _make_payment(db_session, invoice, *, tx_ref="EMR-TEST-0001", status="pending"):
    payment = models.Payment(
        invoice_id=invoice.id,
        gateway="flutterwave",
        tx_ref=tx_ref,
        amount=invoice.amount,
        currency=invoice.currency,
        status=status,
    )
    db_session.add(payment)
    db_session.commit()
    db_session.refresh(payment)
    return payment


def _webhook_payload(tx_ref, *, amount, currency="NGN", status="successful", tx_id=98765):
    return {
        "event": "charge.completed",
        "data": {
            "id": tx_id,
            "tx_ref": tx_ref,
            "status": status,
            "amount": amount,
            "currency": currency,
        },
    }


def _webhook_payload_v4(tx_ref, *, amount, currency="NGN", status="succeeded", tx_id=98765):
    """A Flutterwave **v4** payload: ``type`` + ``status="succeeded"``."""
    return {
        "type": "charge.completed",
        "data": {
            "id": tx_id,
            "tx_ref": tx_ref,
            "status": status,
            "amount": amount,
            "currency": currency,
        },
    }


def _v4_signature(secret: str, raw_body: bytes) -> str:
    """The v4 signature: base64(HMAC-SHA256(secret, raw_body))."""
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


def _post_raw(client, path, payload, headers=None):
    """POST the *exact* JSON bytes so a v4 signature can be precomputed."""
    raw = json.dumps(payload).encode("utf-8")
    merged = {"content-type": "application/json"}
    merged.update(headers or {})
    return client.post(path, content=raw, headers=merged)


# --------------------------------------------------------------------------- #
# Auth + role gates
# --------------------------------------------------------------------------- #
def test_list_invoices_requires_auth(client):
    assert client.get(LIST_PATH).status_code == 401


def test_pay_requires_auth(client):
    assert client.post(f"{LIST_PATH}/1/pay").status_code == 401


def test_verify_payment_requires_auth(client):
    assert client.get("/portal/payments/EMR-X").status_code == 401


def test_webhook_is_public_but_needs_valid_hash(client, db_session, portal_setup, monkeypatch):
    """Unsigned webhooks are rejected when a webhook hash is configured."""
    monkeypatch.setenv("FLW_WEBHOOK_HASH", "super-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"])
    _make_payment(db_session, invoice, tx_ref="EMR-HOOK-1")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-1", amount=invoice.amount),
    )
    assert res.status_code == 401


def test_non_patient_is_forbidden(client, auth_headers):
    assert client.get(LIST_PATH, headers=auth_headers).status_code == 403
    assert client.post(f"{LIST_PATH}/1/pay", headers=auth_headers).status_code == 403


def test_patient_without_linked_record_gets_404(client, patient_headers):
    assert client.get(LIST_PATH, headers=patient_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Invoice listing (self-scoped)
# --------------------------------------------------------------------------- #
def test_patient_lists_only_own_invoices(client, db_session, portal_setup):
    _make_invoice(db_session, portal_setup["patient_a"], description="Visit A")
    _make_invoice(db_session, portal_setup["patient_a"], description="Lab A", status="paid", paid=True)
    _make_invoice(db_session, portal_setup["patient_b"], description="Visit B")

    res = client.get(LIST_PATH, headers=portal_setup["headers_a"])
    assert res.status_code == 200
    data = res.json()
    assert sorted(item["description"] for item in data) == ["Lab A", "Visit A"]
    # Identity is server-side only — the caller *is* the patient.
    assert all("patient_id" not in item for item in data)
    assert {"id", "description", "amount", "currency", "status", "created_at", "paid_at"} == set(
        data[0].keys()
    )


# --------------------------------------------------------------------------- #
# Payment initiation
# --------------------------------------------------------------------------- #
def test_patient_can_initiate_payment(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=18500.0)

    res = client.post(
        f"{LIST_PATH}/{invoice.id}/pay", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["invoice_id"] == invoice.id
    assert data["amount"] == 18500.0
    assert data["currency"] == "NGN"
    assert data["status"] == "pending"
    assert data["mode"] == "mock"
    assert data["tx_ref"].startswith(f"EMR-{invoice.id}-")
    # Mock mode points the browser at our own simulated checkout.
    assert f"/payments/mock-checkout/{data['tx_ref']}" in data["checkout_url"]

    # A pending payment row was recorded for the invoice.
    payment = (
        db_session.query(models.Payment)
        .filter(models.Payment.tx_ref == data["tx_ref"])
        .one()
    )
    assert payment.status == "pending"
    assert payment.invoice_id == invoice.id


def test_cannot_pay_another_patients_invoice(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_b"])
    res = client.post(
        f"{LIST_PATH}/{invoice.id}/pay", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 404
    # Nothing was created for patient B's invoice.
    assert db_session.query(models.Payment).count() == 0


def test_cannot_pay_unknown_invoice(client, portal_setup):
    res = client.post(f"{LIST_PATH}/999999/pay", headers=portal_setup["headers_a"])
    assert res.status_code == 404


def test_cannot_pay_already_paid_invoice(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], status="paid", paid=True)
    res = client.post(
        f"{LIST_PATH}/{invoice.id}/pay", headers=portal_setup["headers_a"]
    )
    assert res.status_code == 409


# --------------------------------------------------------------------------- #
# Mock checkout + polling
# --------------------------------------------------------------------------- #
def test_mock_checkout_settles_invoice(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=9000.0)
    initiation = client.post(
        f"{LIST_PATH}/{invoice.id}/pay", headers=portal_setup["headers_a"]
    ).json()

    res = client.get(initiation["checkout_url"], follow_redirects=False)
    assert res.status_code == 303
    assert "status=successful" in res.headers["location"]

    db_session.refresh(invoice)
    assert invoice.status == "paid"
    assert invoice.paid_at is not None


def test_verify_reports_pending_then_successful(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"])
    initiation = client.post(
        f"{LIST_PATH}/{invoice.id}/pay", headers=portal_setup["headers_a"]
    ).json()
    tx_ref = initiation["tx_ref"]

    pending = client.get(
        f"/portal/payments/{tx_ref}", headers=portal_setup["headers_a"]
    )
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending"
    assert pending.json()["invoice_status"] == "unpaid"

    client.get(initiation["checkout_url"], follow_redirects=False)

    settled = client.get(
        f"/portal/payments/{tx_ref}", headers=portal_setup["headers_a"]
    )
    assert settled.status_code == 200
    body = settled.json()
    assert body["status"] == "successful"
    assert body["invoice_status"] == "paid"
    assert body["flutterwave_tx_id"]


def test_cannot_verify_another_patients_payment(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_b"])
    _make_payment(db_session, invoice, tx_ref="EMR-OTHER-1")

    res = client.get("/portal/payments/EMR-OTHER-1", headers=portal_setup["headers_a"])
    assert res.status_code == 404


def test_mock_checkout_disabled_when_configured(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_SECRET_KEY", "FLWSECK-test")
    invoice = _make_invoice(db_session, portal_setup["patient_a"])
    _make_payment(db_session, invoice, tx_ref="EMR-LIVE-1")

    res = client.get("/payments/mock-checkout/EMR-LIVE-1")
    assert res.status_code == 404


# --------------------------------------------------------------------------- #
# Webhook
# --------------------------------------------------------------------------- #
def test_webhook_marks_invoice_paid_in_dev_mode(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=12000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-HOOK-DEV")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-DEV", amount=12000.0),
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "success"
    db_session.refresh(invoice)
    assert invoice.status == "paid"


def test_webhook_accepts_valid_signature(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_WEBHOOK_HASH", "super-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"])
    _make_payment(db_session, invoice, tx_ref="EMR-HOOK-OK")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-OK", amount=invoice.amount, tx_id=555),
        headers={"verif-hash": "super-secret"},
    )
    assert res.status_code == 200, res.text
    db_session.refresh(invoice)
    assert invoice.status == "paid"


def test_webhook_rejects_wrong_signature(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_WEBHOOK_HASH", "super-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"])
    _make_payment(db_session, invoice, tx_ref="EMR-HOOK-BAD")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-BAD", amount=invoice.amount),
        headers={"verif-hash": "not-the-hash"},
    )
    assert res.status_code == 401
    db_session.refresh(invoice)
    assert invoice.status == "unpaid"


def test_webhook_rejects_amount_mismatch(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=12000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-HOOK-AMT")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-AMT", amount=1.0),
    )
    assert res.status_code == 400
    db_session.refresh(invoice)
    assert invoice.status == "unpaid"


def test_webhook_rejects_currency_mismatch(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=12000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-HOOK-CUR")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-CUR", amount=12000.0, currency="USD"),
    )
    assert res.status_code == 400
    db_session.refresh(invoice)
    assert invoice.status == "unpaid"


def test_webhook_unknown_tx_ref_returns_404(client, portal_setup):
    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-DOES-NOT-EXIST", amount=100.0),
    )
    assert res.status_code == 404


def test_webhook_failed_payment_does_not_settle_invoice(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=12000.0)
    payment = _make_payment(db_session, invoice, tx_ref="EMR-HOOK-FAIL")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-HOOK-FAIL", amount=12000.0, status="failed"),
    )
    assert res.status_code == 200
    assert res.json()["status"] == "ignored"
    db_session.refresh(invoice)
    db_session.refresh(payment)
    assert invoice.status == "unpaid"
    assert payment.status == "failed"


# --------------------------------------------------------------------------- #
# billing helper unit checks
# --------------------------------------------------------------------------- #
def test_verify_webhook_signature_rules(monkeypatch):
    monkeypatch.delenv("FLW_SECRET_KEY", raising=False)
    monkeypatch.delenv("FLW_WEBHOOK_HASH", raising=False)
    # Dev mode: unsigned callbacks are tolerated.
    assert billing.verify_webhook_signature(None) is True

    monkeypatch.setenv("FLW_WEBHOOK_HASH", "abc")
    assert billing.verify_webhook_signature("abc") is True
    assert billing.verify_webhook_signature("wrong") is False
    assert billing.verify_webhook_signature(None) is False

    monkeypatch.delenv("FLW_WEBHOOK_HASH", raising=False)
    monkeypatch.setenv("FLW_SECRET_KEY", "FLWSECK-x")
    # Live gateway but no hash configured: refuse unsigned callbacks.
    assert billing.verify_webhook_signature(None) is False


def test_amount_matches_tolerance():
    assert billing.amount_matches(1000.0, 1000.0) is True
    assert billing.amount_matches(1000.0, "1000.00") is True
    assert billing.amount_matches(1000.0, 1000.02) is False
    assert billing.amount_matches(1000.0, None) is False


# --------------------------------------------------------------------------- #
# Webhook hardening: v4 signature, idempotency, audit trail
# --------------------------------------------------------------------------- #
def test_verify_flutterwave_signature_v4_and_v3(monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "s3cr3t")
    body = b'{"hello":"world"}'

    good = billing.expected_v4_signature(body, "s3cr3t")
    assert billing.verify_flutterwave_signature(body, signature_header=good) is True
    assert billing.verify_flutterwave_signature(body, signature_header="nope") is False

    # v3 fallback: the shared secret echoed verbatim.
    assert billing.verify_flutterwave_signature(body, verif_hash_header="s3cr3t") is True
    assert billing.verify_flutterwave_signature(body, verif_hash_header="bad") is False

    # Neither header present -> rejected.
    assert billing.verify_flutterwave_signature(body) is False


def test_v4_signature_is_body_sensitive(monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "s3cr3t")
    signature = billing.expected_v4_signature(b'{"a":1}', "s3cr3t")
    # A tampered body must not verify against the original signature.
    assert billing.verify_flutterwave_signature(b'{"a":2}', signature_header=signature) is False


def test_verify_flutterwave_signature_requires_secret_in_production(monkeypatch):
    monkeypatch.delenv("FLW_SECRET_HASH", raising=False)
    monkeypatch.delenv("FLW_WEBHOOK_HASH", raising=False)

    monkeypatch.setenv("ENV", "production")
    assert billing.verify_flutterwave_signature(b"{}") is False

    monkeypatch.setenv("ENV", "development")
    assert billing.verify_flutterwave_signature(b"{}") is True


def test_webhook_accepts_v4_signature(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "v4-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=15000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-V4-OK")

    payload = _webhook_payload_v4("EMR-V4-OK", amount=15000.0)
    raw = json.dumps(payload).encode("utf-8")
    res = client.post(
        "/payments/flutterwave/webhook",
        content=raw,
        headers={
            "content-type": "application/json",
            "flutterwave-signature": _v4_signature("v4-secret", raw),
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "success"

    db_session.refresh(invoice)
    assert invoice.status == "paid"


def test_webhook_rejects_bad_v4_signature(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "v4-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=15000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-V4-BAD")

    res = _post_raw(
        client,
        "/payments/flutterwave/webhook",
        _webhook_payload_v4("EMR-V4-BAD", amount=15000.0),
        headers={"flutterwave-signature": "not-the-signature"},
    )
    assert res.status_code == 401
    db_session.refresh(invoice)
    assert invoice.status == "unpaid"


def test_webhook_rejects_when_both_headers_missing(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "v4-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=15000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-NO-HEADERS")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-NO-HEADERS", amount=15000.0),
    )
    assert res.status_code == 401
    db_session.refresh(invoice)
    assert invoice.status == "unpaid"


def test_webhook_rejected_in_production_without_secret(client, db_session, portal_setup, monkeypatch):
    monkeypatch.delenv("FLW_SECRET_HASH", raising=False)
    monkeypatch.delenv("FLW_WEBHOOK_HASH", raising=False)
    monkeypatch.setenv("ENV", "production")

    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=15000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-PROD")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-PROD", amount=15000.0),
    )
    assert res.status_code == 401
    db_session.refresh(invoice)
    assert invoice.status == "unpaid"


def test_webhook_is_idempotent_for_an_already_paid_invoice(
    client, db_session, portal_setup, monkeypatch
):
    monkeypatch.setenv("FLW_SECRET_HASH", "v4-secret")
    invoice = _make_invoice(
        db_session, portal_setup["patient_a"], amount=15000.0, status="paid", paid=True
    )
    _make_payment(db_session, invoice, tx_ref="EMR-IDEMPOTENT")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-IDEMPOTENT", amount=15000.0),
        headers={"verif-hash": "v4-secret"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "success"
    # The duplicate delivery must not write a second audit entry.
    assert (
        db_session.query(models.AuditLog)
        .filter(models.AuditLog.action == "INVOICE_PAID")
        .count()
        == 0
    )


def test_webhook_writes_audit_entry(client, db_session, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "v4-secret")
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=12000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-AUDIT")

    res = client.post(
        "/payments/flutterwave/webhook",
        json=_webhook_payload("EMR-AUDIT", amount=12000.0),
        headers={"verif-hash": "v4-secret"},
    )
    assert res.status_code == 200, res.text

    entry = (
        db_session.query(models.AuditLog)
        .filter(models.AuditLog.action == "INVOICE_PAID")
        .one()
    )
    assert entry.actor_name == "Flutterwave Webhook"
    assert entry.actor_id is None
    assert entry.resource_type == "invoice"
    assert entry.resource_id == str(invoice.id)
    assert entry.patient_id == invoice.patient_id


def test_webhook_alias_route_settles_invoice(client, db_session, portal_setup):
    invoice = _make_invoice(db_session, portal_setup["patient_a"], amount=8000.0)
    _make_payment(db_session, invoice, tx_ref="EMR-ALIAS")

    res = client.post(
        "/webhooks/flutterwave",
        json=_webhook_payload("EMR-ALIAS", amount=8000.0),
    )
    assert res.status_code == 200, res.text
    db_session.refresh(invoice)
    assert invoice.status == "paid"


def test_webhook_rejects_non_json_body(client, portal_setup, monkeypatch):
    monkeypatch.setenv("FLW_SECRET_HASH", "v4-secret")
    res = client.post(
        "/payments/flutterwave/webhook",
        content=b"not-json",
        headers={"content-type": "application/json", "verif-hash": "v4-secret"},
    )
    assert res.status_code == 400
