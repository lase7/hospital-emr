"""Tests for the /lab router (order workflow + result entry)."""


def _order(client, headers, encounter, **overrides):
    payload = {
        "encounter_id": encounter["id"],
        "test_name": "CBC",
        "reference_range": "4.5-11.0 x10^9/L",
    }
    payload.update(overrides)
    return client.post("/lab/", json=payload, headers=headers)


def test_create_lab_order_derives_patient_from_encounter(client, auth_headers, encounter):
    response = _order(client, auth_headers, encounter)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert body["is_abnormal"] is False
    assert body["completed_by"] is None
    assert body["completed_at"] is None
    assert body["patient_id"] == encounter["patient_id"]
    assert body["test_name"] == "CBC"


def test_nurse_can_order_lab(client, nurse_headers, encounter):
    assert _order(client, nurse_headers, encounter).status_code == 201


def test_lab_tech_cannot_order_lab(client, lab_tech_headers, encounter):
    assert _order(client, lab_tech_headers, encounter).status_code == 403


def test_pharmacist_cannot_order_lab(client, pharmacist_headers, encounter):
    assert _order(client, pharmacist_headers, encounter).status_code == 403


def test_create_lab_order_unknown_encounter(client, auth_headers):
    assert _order(client, auth_headers, {"id": 999999}).status_code == 404


def test_create_lab_order_requires_auth(client, encounter):
    assert (
        client.post(
            "/lab/", json={"encounter_id": encounter["id"], "test_name": "CBC"}
        ).status_code
        == 401
    )


def test_complete_lab_order_records_result(client, auth_headers, lab_tech_headers, encounter):
    created = _order(client, auth_headers, encounter).json()

    response = client.post(
        f"/lab/{created['id']}/complete",
        json={"result_value": "13.2 x10^9/L", "is_abnormal": True},
        headers=lab_tech_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["result_value"] == "13.2 x10^9/L"
    assert body["is_abnormal"] is True
    assert body["completed_by"] is not None
    assert body["completed_at"] is not None
    # Reference range from the original order is preserved when not overridden.
    assert body["reference_range"] == "4.5-11.0 x10^9/L"


def test_doctor_cannot_complete_lab_order(client, auth_headers, encounter):
    created = _order(client, auth_headers, encounter).json()
    response = client.post(
        f"/lab/{created['id']}/complete",
        json={"result_value": "Normal"},
        headers=auth_headers,
    )
    assert response.status_code == 403


def test_complete_lab_order_twice_conflicts(client, auth_headers, lab_tech_headers, encounter):
    created = _order(client, auth_headers, encounter).json()
    client.post(
        f"/lab/{created['id']}/complete",
        json={"result_value": "Normal"},
        headers=lab_tech_headers,
    )
    response = client.post(
        f"/lab/{created['id']}/complete",
        json={"result_value": "Normal"},
        headers=lab_tech_headers,
    )
    assert response.status_code == 409


def test_complete_unknown_lab_order(client, lab_tech_headers):
    response = client.post(
        "/lab/999999/complete",
        json={"result_value": "Normal"},
        headers=lab_tech_headers,
    )
    assert response.status_code == 404


def test_list_lab_orders_filtered_by_status(client, auth_headers, lab_tech_headers, encounter):
    first = _order(client, auth_headers, encounter, test_name="CBC").json()
    _order(client, auth_headers, encounter, test_name="LFT")
    client.post(
        f"/lab/{first['id']}/complete",
        json={"result_value": "Normal"},
        headers=lab_tech_headers,
    )

    pending = client.get("/lab/", params={"status": "pending"}, headers=auth_headers)
    assert pending.status_code == 200
    assert [o["test_name"] for o in pending.json()] == ["LFT"]

    completed = client.get("/lab/", params={"status": "completed"}, headers=auth_headers)
    assert [o["test_name"] for o in completed.json()] == ["CBC"]


def test_list_lab_orders_filtered_by_patient(client, auth_headers, encounter):
    _order(client, auth_headers, encounter)
    response = client.get(
        "/lab/", params={"patient_id": encounter["patient_id"]}, headers=auth_headers
    )
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_lab_order(client, auth_headers, encounter):
    created = _order(client, auth_headers, encounter).json()
    response = client.get(f"/lab/{created['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_lab_order_not_found(client, auth_headers):
    assert client.get("/lab/999999", headers=auth_headers).status_code == 404


def test_update_lab_order(client, auth_headers, encounter):
    created = _order(client, auth_headers, encounter).json()
    response = client.put(
        f"/lab/{created['id']}",
        json={"test_name": "Full Blood Count", "reference_range": "4-11"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["test_name"] == "Full Blood Count"
    assert body["reference_range"] == "4-11"
