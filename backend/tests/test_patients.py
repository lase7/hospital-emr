"""Tests for the /patients router."""


def _payload(**overrides):
    data = {
        "mrn": "MRN-500000",
        "first_name": "Alice",
        "last_name": "Zimmer",
        "dob": "1990-02-02",
        "gender": "female",
        "phone": "+1-555-1234",
        "blood_group": "A+",
        "allergies": "None known",
    }
    data.update(overrides)
    return data


def test_create_patient(client, auth_headers):
    response = client.post("/patients/", json=_payload(), headers=auth_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["mrn"] == "MRN-500000"
    assert body["first_name"] == "Alice"
    assert body["id"] > 0


def test_create_patient_duplicate_mrn_conflicts(client, auth_headers):
    assert client.post("/patients/", json=_payload(), headers=auth_headers).status_code == 201
    response = client.post("/patients/", json=_payload(), headers=auth_headers)
    assert response.status_code == 409


def test_create_patient_requires_auth(client):
    assert client.post("/patients/", json=_payload()).status_code == 401


def test_create_patient_validates_gender(client, auth_headers):
    response = client.post(
        "/patients/", json=_payload(gender="unicorn"), headers=auth_headers
    )
    assert response.status_code == 422


def test_get_patient(client, auth_headers, patient):
    response = client.get(f"/patients/{patient['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["mrn"] == patient["mrn"]


def test_get_patient_not_found(client, auth_headers):
    response = client.get("/patients/999999", headers=auth_headers)
    assert response.status_code == 404


def test_list_patients(client, auth_headers):
    client.post("/patients/", json=_payload(mrn="MRN-A", last_name="Alpha"), headers=auth_headers)
    client.post("/patients/", json=_payload(mrn="MRN-B", last_name="Beta"), headers=auth_headers)

    response = client.get("/patients/", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    # ordered by last name
    assert [p["last_name"] for p in body] == ["Alpha", "Beta"]


def test_search_patients_by_name(client, auth_headers):
    client.post("/patients/", json=_payload(mrn="MRN-C", first_name="Gregory", last_name="House"), headers=auth_headers)
    client.post("/patients/", json=_payload(mrn="MRN-D", first_name="Lisa", last_name="Cuddy"), headers=auth_headers)

    response = client.get("/patients/search", params={"q": "house"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["last_name"] == "House"


def test_search_patients_by_full_name(client, auth_headers):
    client.post("/patients/", json=_payload(mrn="MRN-E", first_name="James", last_name="Wilson"), headers=auth_headers)

    response = client.get("/patients/search", params={"q": "james wilson"}, headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_search_patients_by_mrn(client, auth_headers):
    client.post("/patients/", json=_payload(mrn="MRN-FINDME", first_name="Amy", last_name="Farrah"), headers=auth_headers)
    client.post("/patients/", json=_payload(mrn="MRN-OTHER", first_name="Bob", last_name="Baker"), headers=auth_headers)

    response = client.get("/patients/search", params={"q": "findme"}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["mrn"] == "MRN-FINDME"


def test_search_requires_query(client, auth_headers):
    response = client.get("/patients/search", headers=auth_headers)
    assert response.status_code == 422


def test_update_patient(client, auth_headers, patient):
    response = client.put(
        f"/patients/{patient['id']}",
        json={"phone": "+1-999-8888", "allergies": "Peanuts"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["phone"] == "+1-999-8888"
    assert body["allergies"] == "Peanuts"
    assert body["first_name"] == patient["first_name"]  # unchanged


def test_update_patient_mrn_conflict(client, auth_headers, patient):
    other = client.post(
        "/patients/", json=_payload(mrn="MRN-TAKEN"), headers=auth_headers
    ).json()
    response = client.put(
        f"/patients/{other['id']}", json={"mrn": patient["mrn"]}, headers=auth_headers
    )
    assert response.status_code == 409


def test_update_patient_not_found(client, auth_headers):
    response = client.put("/patients/999999", json={"phone": "x"}, headers=auth_headers)
    assert response.status_code == 404


def test_delete_patient(client, auth_headers, patient):
    response = client.delete(f"/patients/{patient['id']}", headers=auth_headers)
    assert response.status_code == 204
    assert client.get(f"/patients/{patient['id']}", headers=auth_headers).status_code == 404


def test_delete_patient_not_found(client, auth_headers):
    assert client.delete("/patients/999999", headers=auth_headers).status_code == 404

