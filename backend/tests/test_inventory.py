"""Tests for the /inventory router."""


def _item(**overrides):
    payload = {
        "name": "Saline 500ml IV",
        "sku": "SUP-SALN-500",
        "category": "Supplies",
        "quantity_in_stock": 120,
        "reorder_level": 40,
        "unit_price": 1.5,
    }
    payload.update(overrides)
    return payload


def test_create_inventory_item(client, storekeeper_headers):
    response = client.post("/inventory/", json=_item(), headers=storekeeper_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["sku"] == "SUP-SALN-500"
    assert body["quantity_in_stock"] == 120
    assert body["is_low_stock"] is False


def test_low_stock_flag_is_computed(client, storekeeper_headers):
    response = client.post(
        "/inventory/",
        json=_item(name="Face Mask N95", sku="SUP-MASK", quantity_in_stock=15, reorder_level=100),
        headers=storekeeper_headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["is_low_stock"] is True


def test_duplicate_sku_conflicts(client, storekeeper_headers):
    client.post("/inventory/", json=_item(), headers=storekeeper_headers)
    response = client.post("/inventory/", json=_item(name="Other"), headers=storekeeper_headers)
    assert response.status_code == 409


def test_create_requires_auth(client):
    assert client.post("/inventory/", json=_item()).status_code == 401


def test_pharmacist_can_read_but_not_write(client, pharmacist_headers):
    assert client.get("/inventory/", headers=pharmacist_headers).status_code == 200
    assert client.post("/inventory/", json=_item(), headers=pharmacist_headers).status_code == 403


def test_patient_role_cannot_read_inventory(client, patient_headers):
    assert client.get("/inventory/", headers=patient_headers).status_code == 403


def test_list_filters_low_stock(client, storekeeper_headers):
    client.post("/inventory/", json=_item(sku="OK-1", quantity_in_stock=100, reorder_level=10), headers=storekeeper_headers)
    client.post("/inventory/", json=_item(sku="LOW-1", name="Gloves", quantity_in_stock=5, reorder_level=50), headers=storekeeper_headers)

    response = client.get("/inventory/", params={"low_stock": True}, headers=storekeeper_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["sku"] == "LOW-1"


def test_search_by_query(client, storekeeper_headers):
    client.post("/inventory/", json=_item(), headers=storekeeper_headers)
    client.post("/inventory/", json=_item(name="Aspirin 81mg", sku="MED-ASPR"), headers=storekeeper_headers)

    response = client.get("/inventory/", params={"q": "aspirin"}, headers=storekeeper_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_update_inventory_item(client, storekeeper_headers):
    created = client.post("/inventory/", json=_item(), headers=storekeeper_headers).json()
    response = client.put(
        f"/inventory/{created['id']}",
        json={"quantity_in_stock": 5, "reorder_level": 10},
        headers=storekeeper_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["quantity_in_stock"] == 5
    assert body["is_low_stock"] is True


def test_update_unknown_item(client, storekeeper_headers):
    response = client.put(
        "/inventory/999999", json={"quantity_in_stock": 5}, headers=storekeeper_headers
    )
    assert response.status_code == 404


def test_delete_inventory_item(client, storekeeper_headers):
    created = client.post("/inventory/", json=_item(), headers=storekeeper_headers).json()
    assert client.delete(f"/inventory/{created['id']}", headers=storekeeper_headers).status_code == 204
    assert client.get(f"/inventory/{created['id']}", headers=storekeeper_headers).status_code == 404


def test_delete_requires_store_role(client, storekeeper_headers, pharmacist_headers):
    created = client.post("/inventory/", json=_item(), headers=storekeeper_headers).json()
    assert client.delete(f"/inventory/{created['id']}", headers=pharmacist_headers).status_code == 403
