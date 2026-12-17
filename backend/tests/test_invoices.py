"""Tests for staff-side billing (``/invoices``).

Covers the role gates (patient gets 403), invoice creation, listing/filtering,
marking a cash payment as paid, and the hand-off to the patient portal — the
invoice raised here must be visible *and* payable via Flutterwave there.
"""
from datetime import date

import pytest

import models
from conftest import create_user, login_headers

COLLECTION = "/invoices"


# --------------------------------------------------------------------------- #
# Fixtures & helpers
# --------------------------------------------------------------------------- #
@pytest.fixture(autouse=True)
def _clear_flw_env(monkeypatch):
    """Run in Flutterwave mock mode (no secret key configured)."""
    monkeypatch.delenv("FLW_SECRET_KEY", raising=False)
    monkeypatch.delenv("FLW_WEBHOOK_HASH", raising=False)


def _make_patient(db_session, *, mrn, first, last, user_id=None):
    patient = models.Patient(
        mrn=mrn,
        first_name=first,
        last_name=last,
        dob=date(1985, 6, 15),
        gender="female",
        phone="+234-802-000-0000",
        blood_group="O+",
        allergies="None known",
        user_id=user_id,
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    return patient


@pytest.fixture()
def billing_patients(db_session):
    """Two unrelated patients to bill."""
    return {
        "first": _make_patient(
            db_session, mrn="MRN-BILL-001", first="Ada", last="Obi"
        ),
        "second": _make_patient(
            db_session, mrn="MRN-BILL-002", first="Tunde", last="Bello"
        ),
    }


def _create_invoice(client, headers, patient, **overrides):
    payload = {
        "patient_id": patient.id,
        "description": "General outpatient consultation",
        "amount": 15000.0,
    }
    payload.update(overrides)
    return client.post(COLLECTION, json=payload, headers=headers)


# --------------------------------------------------------------------------- #
# Authentication & role gates
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "method,path",
    [
        ("get", COLLECTION),
        ("post", COLLECTION),
        ("patch", f"{COLLECTION}/1/mark-paid"),
    ],
)
def test_billing_routes_require_auth(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_patient_role_is_forbidden_on_staff_billing_routes(
    client, db_session, patient_headers, billing_patients
):
    """A ``patient`` must never reach the staff billing endpoints."""
    patient = billing_patients["first"]

    assert client.get(COLLECTION, headers=patient_headers).status_code == 403
    assert (
        client.post(
            COLLECTION,
            json={"patient_id": patient.id, "description": "Sneaky", "amount": 1.0},
            headers=patient_headers,
        ).status_code
        == 403
    )
    # Nothing was created behind the 403.
    assert db_session.query(models.Invoice).count() == 0


def test_patient_role_cannot_mark_invoice_paid(
    client, db_session, billing_patients, super_admin_headers, patient_headers
):
    created = _create_invoice(
        client, super_admin_headers, billing_patients["first"]
    ).json()

    res = client.patch(
        f"{COLLECTION}/{created['id']}/mark-paid", headers=patient_headers
    )
    assert res.status_code == 403

    db_session.expire_all()
    assert db_session.get(models.Invoice, created["id"]).status == "unpaid"


def test_storekeeper_and_lab_tech_are_forbidden(client, header_for, billing_patients):
    for role in ("storekeeper", "lab_tech"):
        headers = header_for(role)
        assert client.get(COLLECTION, headers=headers).status_code == 403
        assert (
            client.post(
                COLLECTION,
                json={
                    "patient_id": billing_patients["first"].id,
                    "description": "Not allowed",
                    "amount": 100.0,
                },
                headers=headers,
            ).status_code
            == 403
        )


# --------------------------------------------------------------------------- #
# Creating invoices
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("role", ["super_admin", "doctor", "nurse", "pharmacist"])
def test_billing_roles_can_create_invoice(
    client, header_for, billing_patients, role
):
    res = _create_invoice(
        client, header_for(role), billing_patients["first"], amount=22500.5
    )
    assert res.status_code == 201, res.text

    body = res.json()
    assert body["patient_id"] == billing_patients["first"].id
    assert body["patient_name"] == "Ada Obi"
    assert body["patient_mrn"] == "MRN-BILL-001"
    assert body["description"] == "General outpatient consultation"
    assert body["amount"] == 22500.5
    assert body["currency"] == "NGN"
    assert body["status"] == "unpaid"
    assert body["paid_at"] is None
    assert body["created_at"]


def test_created_invoice_is_persisted_as_unpaid(
    client, db_session, nurse_headers, billing_patients
):
    created = _create_invoice(client, nurse_headers, billing_patients["second"]).json()

    invoice = db_session.get(models.Invoice, created["id"])
    assert invoice is not None
    assert invoice.status == "unpaid"
    assert invoice.paid_at is None
    assert invoice.currency == "NGN"
    assert invoice.patient_id == billing_patients["second"].id


def test_create_invoice_defaults_currency_to_ngn(client, nurse_headers, billing_patients):
    body = _create_invoice(
        client, nurse_headers, billing_patients["first"], description="Dressing change"
    ).json()
    assert body["currency"] == "NGN"


def test_create_invoice_accepts_explicit_currency(client, nurse_headers, billing_patients):
    body = _create_invoice(
        client, nurse_headers, billing_patients["first"], currency="ngn"
    ).json()
    assert body["currency"] == "NGN"


def test_create_invoice_trims_description(client, nurse_headers, billing_patients):
    body = _create_invoice(
        client, nurse_headers, billing_patients["first"], description="  X-Ray  "
    ).json()
    assert body["description"] == "X-Ray"


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount": 0},
        {"amount": -500},
        {"description": "   "},
        {"description": ""},
        {"currency": "NAIRA"},
    ],
)
def test_create_invoice_rejects_invalid_payload(
    client, nurse_headers, billing_patients, overrides
):
    res = _create_invoice(
        client, nurse_headers, billing_patients["first"], **overrides
    )
    assert res.status_code == 422, res.text


def test_create_invoice_unknown_patient_returns_404(
    client, db_session, super_admin_headers
):
    res = client.post(
        COLLECTION,
        json={"patient_id": 987654, "description": "Ghost visit", "amount": 100.0},
        headers=super_admin_headers,
    )
    assert res.status_code == 404
    assert db_session.query(models.Invoice).count() == 0


# --------------------------------------------------------------------------- #
# Listing & filtering
# --------------------------------------------------------------------------- #
def test_list_invoices_returns_every_patient_newest_first(
    client, db_session, nurse_headers, billing_patients
):
    first = _create_invoice(
        client, nurse_headers, billing_patients["first"], description="Older"
    ).json()
    second = _create_invoice(
        client, nurse_headers, billing_patients["second"], description="Newer"
    ).json()

    res = client.get(COLLECTION, headers=nurse_headers)
    assert res.status_code == 200
    rows = res.json()
    assert [row["id"] for row in rows] == [second["id"], first["id"]]
    # Staff see the patient identity alongside the charge.
    assert {row["patient_mrn"] for row in rows} == {"MRN-BILL-001", "MRN-BILL-002"}
    assert rows[0]["patient_name"] == "Tunde Bello"


def test_list_invoices_filters_by_patient(
    client, nurse_headers, billing_patients
):
    _create_invoice(client, nurse_headers, billing_patients["first"], description="A1")
    _create_invoice(client, nurse_headers, billing_patients["second"], description="B1")

    res = client.get(
        COLLECTION,
        params={"patient_id": billing_patients["first"].id},
        headers=nurse_headers,
    )
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    assert rows[0]["description"] == "A1"


def test_list_invoices_filters_by_status(
    client, super_admin_headers, billing_patients
):
    unpaid = _create_invoice(
        client, super_admin_headers, billing_patients["first"], description="Unpaid one"
    ).json()
    paid = _create_invoice(
        client, super_admin_headers, billing_patients["second"], description="Paid one"
    ).json()
    assert (
        client.patch(
            f"{COLLECTION}/{paid['id']}/mark-paid", headers=super_admin_headers
        ).status_code
        == 200
    )

    unpaid_rows = client.get(
        COLLECTION, params={"status": "unpaid"}, headers=super_admin_headers
    ).json()
    assert [row["id"] for row in unpaid_rows] == [unpaid["id"]]

    paid_rows = client.get(
        COLLECTION, params={"status": "paid"}, headers=super_admin_headers
    ).json()
    assert [row["id"] for row in paid_rows] == [paid["id"]]

    # Both filters combine.
    combined = client.get(
        COLLECTION,
        params={"status": "paid", "patient_id": billing_patients["first"].id},
        headers=super_admin_headers,
    ).json()
    assert combined == []


def test_list_invoices_rejects_unknown_status(client, nurse_headers):
    res = client.get(COLLECTION, params={"status": "partially-paid"}, headers=nurse_headers)
    assert res.status_code == 422


def test_list_invoices_empty(client, pharmacist_headers):
    res = client.get(COLLECTION, headers=pharmacist_headers)
    assert res.status_code == 200
    assert res.json() == []


# --------------------------------------------------------------------------- #
# Marking a cash payment as paid
# --------------------------------------------------------------------------- #
def test_super_admin_can_mark_invoice_paid(
    client, db_session, super_admin_headers, billing_patients
):
    created = _create_invoice(
        client, super_admin_headers, billing_patients["first"], amount=4200.0
    ).json()

    res = client.patch(
        f"{COLLECTION}/{created['id']}/mark-paid", headers=super_admin_headers
    )
    assert res.status_code == 200, res.text

    body = res.json()
    assert body["status"] == "paid"
    assert body["paid_at"] is not None

    db_session.expire_all()
    invoice = db_session.get(models.Invoice, created["id"])
    assert invoice.status == "paid"
    assert invoice.paid_at is not None


@pytest.mark.parametrize("role", ["doctor", "nurse", "pharmacist", "lab_tech"])
def test_only_super_admin_can_mark_invoice_paid(
    client, db_session, header_for, billing_patients, super_admin_headers, role
):
    created = _create_invoice(
        client, super_admin_headers, billing_patients["first"]
    ).json()

    res = client.patch(
        f"{COLLECTION}/{created['id']}/mark-paid", headers=header_for(role)
    )
    assert res.status_code == 403

    db_session.expire_all()
    assert db_session.get(models.Invoice, created["id"]).status == "unpaid"


def test_mark_paid_unknown_invoice_returns_404(client, super_admin_headers):
    assert (
        client.patch(
            f"{COLLECTION}/999999/mark-paid", headers=super_admin_headers
        ).status_code
        == 404
    )


def test_mark_paid_twice_conflicts(
    client, super_admin_headers, billing_patients
):
    created = _create_invoice(
        client, super_admin_headers, billing_patients["first"]
    ).json()
    first = client.patch(
        f"{COLLECTION}/{created['id']}/mark-paid", headers=super_admin_headers
    )
    assert first.status_code == 200

    second = client.patch(
        f"{COLLECTION}/{created['id']}/mark-paid", headers=super_admin_headers
    )
    assert second.status_code == 409


# --------------------------------------------------------------------------- #
# End-to-end: a desk-created invoice is payable in the patient portal
# --------------------------------------------------------------------------- #
def test_invoice_created_by_staff_is_payable_in_patient_portal(
    client, db_session, nurse_headers
):
    portal_user = create_user(db_session, "patient", email="billing.portal@test.local")
    patient = _make_patient(
        db_session,
        mrn="MRN-BILL-PORTAL",
        first="Chidi",
        last="Eze",
        user_id=portal_user.id,
    )
    portal_headers = login_headers(client, portal_user.email)

    # Not visible before the desk raises a charge.
    assert client.get("/portal/invoices", headers=portal_headers).json() == []

    created = _create_invoice(
        client, nurse_headers, patient, description="Nursing procedure", amount=6500.0
    ).json()

    # It shows up in the patient's portal straight away…
    portal_rows = client.get("/portal/invoices", headers=portal_headers).json()
    assert [row["id"] for row in portal_rows] == [created["id"]]
    assert portal_rows[0]["description"] == "Nursing procedure"
    assert portal_rows[0]["status"] == "unpaid"
    # …without leaking staff-only fields.
    assert "patient_id" not in portal_rows[0]

    # …and can be paid through Flutterwave (mock checkout in dev).
    checkout = client.post(
        f"/portal/invoices/{created['id']}/pay", headers=portal_headers
    )
    assert checkout.status_code == 201, checkout.text
    assert checkout.json()["mode"] == "mock"
    assert checkout.json()["amount"] == 6500.0
    assert checkout.json()["currency"] == "NGN"

    client.get(checkout.json()["checkout_url"], follow_redirects=False)

    db_session.expire_all()
    assert db_session.get(models.Invoice, created["id"]).status == "paid"
