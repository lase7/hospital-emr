"""Tests for the /vitals router."""


def _payload(encounter_id, **overrides):
    data = {
        "encounter_id": encounter_id,
        "bp_systolic": 120,
        "bp_diastolic": 80,
        "heart_rate": 72,
        "temp_c": 36.7,
        "spo2": 98,
    }
    data.update(overrides)
    return data


def test_create_vitals(client, auth_headers, encounter):
    response = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["encounter_id"] == encounter["id"]
    assert body["bp_systolic"] == 120
    assert body["spo2"] == 98
    assert body["recorded_at"]


def test_create_vitals_unknown_encounter(client, auth_headers):
    response = client.post("/vitals/", json=_payload(999999), headers=auth_headers)
    assert response.status_code == 404


def test_create_vitals_requires_auth(client, encounter):
    assert client.post("/vitals/", json=_payload(encounter["id"])).status_code == 401


def test_create_vitals_validates_spo2_range(client, auth_headers, encounter):
    response = client.post(
        "/vitals/", json=_payload(encounter["id"], spo2=150), headers=auth_headers
    )
    assert response.status_code == 422


def test_get_vitals(client, auth_headers, encounter):
    created = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    response = client.get(f"/vitals/{created['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_vitals_not_found(client, auth_headers):
    assert client.get("/vitals/999999", headers=auth_headers).status_code == 404


def test_list_vitals_by_encounter(client, auth_headers, encounter):
    client.post("/vitals/", json=_payload(encounter["id"]), headers=auth_headers)
    client.post(
        "/vitals/", json=_payload(encounter["id"], heart_rate=88), headers=auth_headers
    )
    response = client.get(
        "/vitals/", params={"encounter_id": encounter["id"]}, headers=auth_headers
    )
    assert response.status_code == 200
    assert len(response.json()) == 2


def test_update_vitals(client, auth_headers, encounter):
    created = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    response = client.put(
        f"/vitals/{created['id']}", json={"heart_rate": 95}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["heart_rate"] == 95
    assert body["bp_systolic"] == 120  # unchanged


def test_update_vitals_not_found(client, auth_headers):
    response = client.put("/vitals/999999", json={"heart_rate": 95}, headers=auth_headers)
    assert response.status_code == 404


def test_delete_vitals(client, auth_headers, encounter):
    created = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    response = client.delete(f"/vitals/{created['id']}", headers=auth_headers)
    assert response.status_code == 204
    assert client.get(f"/vitals/{created['id']}", headers=auth_headers).status_code == 404

