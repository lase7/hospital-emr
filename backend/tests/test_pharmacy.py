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
