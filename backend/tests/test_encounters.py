"""Tests for the /encounters router."""


def test_create_encounter_defaults_to_current_doctor(client, auth_headers, patient, doctor_user):
    payload = {"patient_id": patient["id"], "chief_complaint": "Cough"}
    response = client.post("/encounters/", json=payload, headers=auth_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["doctor_id"] == doctor_user.id
    assert body["status"] == "open"
    assert body["patient_id"] == patient["id"]


def test_create_encounter_unknown_patient(client, auth_headers):
    response = client.post(
        "/encounters/", json={"patient_id": 999999}, headers=auth_headers
    )
    assert response.status_code == 404


def test_create_encounter_requires_auth(client, patient):
    assert client.post("/encounters/", json={"patient_id": patient["id"]}).status_code == 401


def test_create_encounter_rejects_bad_status(client, auth_headers, patient):
    response = client.post(
        "/encounters/",
        json={"patient_id": patient["id"], "status": "archived"},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_get_encounter(client, auth_headers, encounter):
    response = client.get(f"/encounters/{encounter['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["id"] == encounter["id"]


def test_get_encounter_not_found(client, auth_headers):
    assert client.get("/encounters/999999", headers=auth_headers).status_code == 404


def test_list_encounters_filtered_by_patient(client, auth_headers, patient, encounter):
    response = client.get(
        "/encounters/", params={"patient_id": patient["id"]}, headers=auth_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == encounter["id"]


def test_list_encounters_filtered_by_status(client, auth_headers, patient, encounter):
    open_only = client.get("/encounters/", params={"status": "open"}, headers=auth_headers)
    assert open_only.status_code == 200
    assert len(open_only.json()) == 1

    closed_only = client.get("/encounters/", params={"status": "closed"}, headers=auth_headers)
    assert closed_only.status_code == 200
    assert closed_only.json() == []


def test_update_encounter_closes_it(client, auth_headers, encounter):
    response = client.put(
        f"/encounters/{encounter['id']}",
        json={"status": "closed", "diagnosis": "Resolved"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "closed"
    assert body["diagnosis"] == "Resolved"


def test_update_encounter_not_found(client, auth_headers):
    response = client.put(
        "/encounters/999999", json={"status": "closed"}, headers=auth_headers
    )
    assert response.status_code == 404


def test_delete_encounter(client, auth_headers, encounter):
    response = client.delete(f"/encounters/{encounter['id']}", headers=auth_headers)
    assert response.status_code == 204
    assert client.get(f"/encounters/{encounter['id']}", headers=auth_headers).status_code == 404


def test_delete_encounter_not_found(client, auth_headers):
    assert client.delete("/encounters/999999", headers=auth_headers).status_code == 404

