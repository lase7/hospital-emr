"""Tests for the /pharmacy router (dispensing + automatic stock deduction)."""


def _make_item(client, headers, *, name="Amoxicillin", sku="MED-AMOX", qty=100, reorder=10):
    payload = {
        "name": name,
        "sku": sku,
        "category": "Medication",
        "quantity_in_stock": qty,
        "reorder_level": reorder,
        "unit_price": 0.5,
    }
    response = client.post("/inventory/", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _make_rx(client, headers, encounter, *, item_id=None, name="Amoxicillin", quantity=10):
    payload = {
        "encounter_id": encounter["id"],
        "medication_name": name,
        "dosage": "500 mg",
        "frequency": "three times daily",
        "duration_days": 7,
        "inventory_item_id": item_id,
        "quantity": quantity,
    }
    response = client.post("/prescriptions/", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_dispense_decrements_stock(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)

    response = client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["prescription"]["status"] == "dispensed"
    assert body["prescription"]["dispensed_by"] is not None
    assert body["prescription"]["dispensed_at"] is not None
    assert body["remaining_stock"] == 90
    assert body["inventory_item"]["quantity_in_stock"] == 90

    # Confirm the change is persisted.
    stored = client.get(f"/inventory/{item['id']}", headers=storekeeper_headers)
    assert stored.json()["quantity_in_stock"] == 90


def test_dispense_matches_inventory_by_name(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    _make_item(client, storekeeper_headers, name="Paracetamol", sku="MED-PARA", qty=50)
    rx = _make_rx(
        client, auth_headers, encounter, item_id=None, name="Paracetamol", quantity=5
    )

    response = client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers)
    assert response.status_code == 200, response.text
    assert response.json()["remaining_stock"] == 45


def test_dispense_insufficient_stock(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=3)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)

    response = client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers)
    assert response.status_code == 400
    # Stock must be untouched after a failed dispense.
    stored = client.get(f"/inventory/{item['id']}", headers=storekeeper_headers)
    assert stored.json()["quantity_in_stock"] == 3


def test_dispense_without_matching_inventory(
    client, auth_headers, pharmacist_headers, encounter
):
    rx = _make_rx(
        client, auth_headers, encounter, item_id=None, name="Unobtainium", quantity=1
    )
    response = client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers)
    assert response.status_code == 400


def test_dispense_twice_conflicts(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)

    assert client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers).status_code == 200
    response = client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers)
    assert response.status_code == 409


def test_dispense_unknown_prescription(client, pharmacist_headers):
    assert (
        client.post("/pharmacy/dispense/999999", headers=pharmacist_headers).status_code == 404
    )


def test_doctor_cannot_dispense(
    client, auth_headers, storekeeper_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"])
    assert (
        client.post(f"/pharmacy/dispense/{rx['id']}", headers=auth_headers).status_code == 403
    )


def test_nurse_cannot_dispense(
    client, auth_headers, storekeeper_headers, nurse_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"])
    assert (
        client.post(f"/pharmacy/dispense/{rx['id']}", headers=nurse_headers).status_code == 403
    )


def test_storekeeper_cannot_dispense(
    client, auth_headers, storekeeper_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"])
    assert (
        client.post(f"/pharmacy/dispense/{rx['id']}", headers=storekeeper_headers).status_code
        == 403
    )


def test_queue_lists_pending_then_excludes_dispensed(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)

    pending = client.get("/pharmacy/queue", headers=pharmacist_headers)
    assert pending.status_code == 200
    assert [p["id"] for p in pending.json()] == [rx["id"]]

    client.post(f"/pharmacy/dispense/{rx['id']}", headers=pharmacist_headers)

    after = client.get("/pharmacy/queue", headers=pharmacist_headers)
    assert after.json() == []

    all_rx = client.get(
        "/pharmacy/queue", params={"status": "dispensed"}, headers=pharmacist_headers
    )
    assert [p["id"] for p in all_rx.json()] == [rx["id"]]


# --------------------------------------------------------------------------- #
# Pharmacist Clinical Screening Workspace
# --------------------------------------------------------------------------- #
def _verify(client, headers, rx_id):
    return client.post(f"/pharmacy/prescriptions/{rx_id}/verify", headers=headers)


def _query(client, headers, rx_id, note):
    return client.post(
        f"/pharmacy/prescriptions/{rx_id}/query",
        json={"query_note": note},
        headers=headers,
    )


def _dispense(client, headers, rx_id, **payload):
    return client.post(
        f"/pharmacy/prescriptions/{rx_id}/dispense",
        json=payload or None,
        headers=headers,
    )


def test_queue_item_is_enriched(
    client, auth_headers, storekeeper_headers, pharmacist_headers, patient, encounter
):
    item = _make_item(client, storekeeper_headers, qty=42)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=7)

    rows = client.get("/pharmacy/queue", headers=pharmacist_headers).json()
    row = next(r for r in rows if r["id"] == rx["id"])

    assert row["patient_name"] == "John Doe"
    assert row["patient_mrn"] == patient["mrn"]
    assert row["allergies"] == "None known"
    assert row["pharmacy_status"] == "pending_screen"
    assert row["status"] == "pending"
    assert row["is_tto"] is False
    assert row["inventory_item_name"] == "Amoxicillin"
    assert row["inventory_stock"] == 42
    assert row["prescriber_name"] is not None


def test_queue_priority_puts_tto_first(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    plain = _make_rx(client, auth_headers, encounter, item_id=item["id"], name="Amoxicillin")
    tto = _make_rx(client, auth_headers, encounter, item_id=item["id"], name="Paracetamol")
    # Flag the second prescription as a discharge (TTO) medication.
    toggled = client.put(
        f"/prescriptions/{tto['id']}", json={"is_tto": True}, headers=auth_headers
    )
    assert toggled.status_code == 200, toggled.text

    ids = [row["id"] for row in client.get("/pharmacy/queue", headers=pharmacist_headers).json()]
    assert ids.index(tto["id"]) < ids.index(plain["id"])


def test_verify_then_dispense_deducts_stock_and_audits(
    client,
    auth_headers,
    storekeeper_headers,
    pharmacist_headers,
    super_admin_headers,
    encounter,
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)

    # A prescription cannot be dispensed before it is clinically verified.
    premature = _dispense(client, pharmacist_headers, rx["id"], dispense_quantity=10)
    assert premature.status_code == 400
    assert (
        client.get(f"/inventory/{item['id']}", headers=storekeeper_headers).json()[
            "quantity_in_stock"
        ]
        == 100
    )

    verified = _verify(client, pharmacist_headers, rx["id"])
    assert verified.status_code == 200, verified.text
    assert verified.json()["pharmacy_status"] == "verified"
    assert verified.json()["pharmacy_verified_at"] is not None
    assert verified.json()["pharmacy_verified_by_user_id"] is not None

    dispensed = _dispense(
        client, pharmacist_headers, rx["id"], dispense_quantity=10, batch_number="BATCH-XYZ"
    )
    assert dispensed.status_code == 200, dispensed.text
    body = dispensed.json()
    assert body["prescription"]["status"] == "dispensed"
    assert body["prescription"]["pharmacy_status"] == "dispensed"
    assert body["prescription"]["dispense_quantity"] == 10
    assert body["prescription"]["batch_number"] == "BATCH-XYZ"
    assert body["prescription"]["dispensed_by_user_id"] is not None
    assert body["remaining_stock"] == 90
    assert body["inventory_item"]["quantity_in_stock"] == 90

    # Dispensing the same prescription again conflicts.
    assert _dispense(client, pharmacist_headers, rx["id"]).status_code == 409

    # The dispense is written to the audit trail.
    logs = client.get(
        "/audit-logs",
        params={"action": "DISPENSE_PRESCRIPTION"},
        headers=super_admin_headers,
    ).json()
    event = next(log for log in logs if log["target_id"] == str(rx["id"]))
    assert event["actor_role"] == "pharmacist"
    assert event["details"]["batch_number"] == "BATCH-XYZ"
    assert event["details"]["remaining_stock"] == 90


def test_new_dispense_without_quantity_leaves_stock_untouched(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=30)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)
    _verify(client, pharmacist_headers, rx["id"])

    response = _dispense(client, pharmacist_headers, rx["id"])
    assert response.status_code == 200, response.text
    # No dispense_quantity => no stock reconciliation, but the Rx is released.
    assert response.json()["prescription"]["status"] == "dispensed"
    assert response.json()["remaining_stock"] == 30
    assert (
        client.get(f"/inventory/{item['id']}", headers=storekeeper_headers).json()[
            "quantity_in_stock"
        ]
        == 30
    )


def test_new_dispense_insufficient_stock_conflicts(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=3)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)
    _verify(client, pharmacist_headers, rx["id"])

    response = _dispense(client, pharmacist_headers, rx["id"], dispense_quantity=10)
    assert response.status_code == 409
    assert (
        client.get(f"/inventory/{item['id']}", headers=storekeeper_headers).json()[
            "quantity_in_stock"
        ]
        == 3
    )


def test_query_requires_a_reason(client, auth_headers, pharmacist_headers, encounter):
    rx = _make_rx(client, auth_headers, encounter)

    assert _query(client, pharmacist_headers, rx["id"], "").status_code == 400
    assert _query(client, pharmacist_headers, rx["id"], "no").status_code == 400

    ok = _query(
        client,
        pharmacist_headers,
        rx["id"],
        "Dose looks high for the last recorded renal function.",
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["pharmacy_status"] == "queried"
    assert "renal function" in body["pharmacy_query_note"]

    # A queried prescription is blocked from dispensing until re-verified.
    assert _dispense(client, pharmacist_headers, rx["id"]).status_code == 400

    verified = _verify(client, pharmacist_headers, rx["id"])
    assert verified.json()["pharmacy_status"] == "verified"
    assert verified.json()["pharmacy_query_note"] is None


def test_query_and_verify_are_audited(
    client, auth_headers, pharmacist_headers, super_admin_headers, encounter
):
    rx = _make_rx(client, auth_headers, encounter)
    _query(client, pharmacist_headers, rx["id"], "Please confirm the intended dose.")
    _verify(client, pharmacist_headers, rx["id"])

    actions = {
        log["action"]
        for log in client.get(
            "/audit-logs", params={"actor_role": "pharmacist"}, headers=super_admin_headers
        ).json()
    }
    assert {"QUERY_PRESCRIPTION", "VERIFY_PRESCRIPTION"} <= actions


def test_queue_default_hides_dispensed_and_history_shows_pharmacist(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    rx = _make_rx(client, auth_headers, encounter, item_id=item["id"], quantity=10)
    _verify(client, pharmacist_headers, rx["id"])
    _dispense(client, pharmacist_headers, rx["id"], dispense_quantity=10)

    active = client.get("/pharmacy/queue", headers=pharmacist_headers).json()
    assert rx["id"] not in [row["id"] for row in active]

    history = client.get(
        "/pharmacy/queue", params={"status": "dispensed"}, headers=pharmacist_headers
    ).json()
    row = next(r for r in history if r["id"] == rx["id"])
    assert row["pharmacy_status"] == "dispensed"
    assert row["dispensed_by_name"] is not None
    assert row["dispense_quantity"] == 10
    assert row["dispensed_at"] is not None


def test_queue_filter_by_pharmacy_status(
    client, auth_headers, storekeeper_headers, pharmacist_headers, encounter
):
    item = _make_item(client, storekeeper_headers, qty=100)
    pending = _make_rx(client, auth_headers, encounter, item_id=item["id"], name="Amoxicillin")
    to_verify = _make_rx(
        client, auth_headers, encounter, item_id=item["id"], name="Paracetamol"
    )
    _verify(client, pharmacist_headers, to_verify["id"])

    verified = client.get(
        "/pharmacy/queue", params={"pharmacy_status": "verified"}, headers=pharmacist_headers
    ).json()
    assert [row["id"] for row in verified] == [to_verify["id"]]

    unscreened = client.get(
        "/pharmacy/queue",
        params={"pharmacy_status": "pending_screen"},
        headers=pharmacist_headers,
    ).json()
    assert [row["id"] for row in unscreened] == [pending["id"]]


def test_unknown_prescription_endpoints(
    client, auth_headers, pharmacist_headers, encounter
):
    assert _verify(client, pharmacist_headers, 999999).status_code == 404
    assert (
        _query(client, pharmacist_headers, 999999, "Reason goes here.").status_code == 404
    )
    assert _dispense(client, pharmacist_headers, 999999).status_code == 404


def test_clinicians_and_lab_techs_cannot_screen_or_dispense(
    client,
    auth_headers,
    nurse_headers,
    lab_tech_headers,
    storekeeper_headers,
    patient_headers,
    encounter,
):
    rx = _make_rx(client, auth_headers, encounter)

    # No non-pharmacy role may verify, query or dispense.
    for headers in (nurse_headers, lab_tech_headers, storekeeper_headers, patient_headers):
        assert _verify(client, headers, rx["id"]).status_code == 403
        assert _query(client, headers, rx["id"], "Reason goes here.").status_code == 403
        assert _dispense(client, headers, rx["id"]).status_code == 403

    # The read-only queue is visible to the wider clinical team (doctor, nurse)
    # but not to non-patient-facing roles.
    assert client.get("/pharmacy/queue", headers=auth_headers).status_code == 200
    assert client.get("/pharmacy/queue", headers=nurse_headers).status_code == 200
    for headers in (lab_tech_headers, storekeeper_headers, patient_headers):
        assert client.get("/pharmacy/queue", headers=headers).status_code == 403

    # A doctor may read the queue but cannot verify or dispense.
    assert _verify(client, auth_headers, rx["id"]).status_code == 403
    assert _dispense(client, auth_headers, rx["id"]).status_code == 403
