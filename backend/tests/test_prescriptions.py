"""Tests for the /prescriptions router."""


def _payload(encounter_id, **overrides):
    data = {
        "encounter_id": encounter_id,
        "medication_name": "Amoxicillin",
        "dosage": "500 mg",
        "frequency": "three times daily",
        "duration_days": 7,
    }
    data.update(overrides)
    return data


def test_create_prescription(client, auth_headers, encounter):
    response = client.post(
        "/prescriptions/", json=_payload(encounter["id"]), headers=auth_headers
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["encounter_id"] == encounter["id"]
    assert body["medication_name"] == "Amoxicillin"
    assert body["duration_days"] == 7


def test_create_prescription_unknown_encounter(client, auth_headers):
    response = client.post(
        "/prescriptions/", json=_payload(999999), headers=auth_headers
    )
    assert response.status_code == 404


def test_create_prescription_requires_auth(client, encounter):
    assert client.post("/prescriptions/", json=_payload(encounter["id"])).status_code == 401


def test_create_prescription_requires_medication(client, auth_headers, encounter):
    payload = _payload(encounter["id"])
    del payload["medication_name"]
    response = client.post("/prescriptions/", json=payload, headers=auth_headers)
    assert response.status_code == 422


def test_get_prescription(client, auth_headers, encounter):
    created = client.post(
        "/prescriptions/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    response = client.get(f"/prescriptions/{created['id']}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_prescription_not_found(client, auth_headers):
    assert client.get("/prescriptions/999999", headers=auth_headers).status_code == 404


def test_list_prescriptions_by_encounter(client, auth_headers, encounter):
    client.post("/prescriptions/", json=_payload(encounter["id"]), headers=auth_headers)
    client.post(
        "/prescriptions/",
        json=_payload(encounter["id"], medication_name="Paracetamol"),
        headers=auth_headers,
    )
    response = client.get(
        "/prescriptions/",
        params={"encounter_id": encounter["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert len(response.json()) == 2


def test_update_prescription(client, auth_headers, encounter):
    created = client.post(
        "/prescriptions/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    response = client.put(
        f"/prescriptions/{created['id']}",
        json={"dosage": "1 g", "duration_days": 10},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["dosage"] == "1 g"
    assert body["duration_days"] == 10
    assert body["medication_name"] == "Amoxicillin"  # unchanged


def test_update_prescription_not_found(client, auth_headers):
    response = client.put(
        "/prescriptions/999999", json={"dosage": "1 g"}, headers=auth_headers
    )
    assert response.status_code == 404


def test_delete_prescription(client, auth_headers, encounter):
    created = client.post(
        "/prescriptions/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    response = client.delete(f"/prescriptions/{created['id']}", headers=auth_headers)
    assert response.status_code == 204
    assert client.get(f"/prescriptions/{created['id']}", headers=auth_headers).status_code == 404


# --------------------------------------------------------------------------- #
# Clinical-safety guard: allergy conflicts block prescription creation
# --------------------------------------------------------------------------- #
def _set_allergies(client, auth_headers, patient, allergies):
    """Record allergies on the patient so the safety guard can be exercised."""
    response = client.put(
        f"/patients/{patient['id']}",
        json={"allergies": allergies},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_allergy_conflict_blocks_prescription_with_409(
    client, auth_headers, patient, encounter
):
    _set_allergies(client, auth_headers, patient, "Penicillin, Sulfa")

    response = client.post(
        "/prescriptions/",
        json=_payload(encounter["id"], medication_name="Amoxicillin"),
        headers=auth_headers,
    )
    assert response.status_code == 409, response.text

    detail = response.json()["detail"]
    assert detail["error"] == "allergy_conflict"
    assert detail["conflict"]["medication"] == "Amoxicillin"
    assert "Penicillin" in detail["conflict"]["allergy"]
    assert detail["conflict"]["severity"] == "critical"
    assert detail["message"]

    # The blocked prescription must not have been persisted.
    listing = client.get(
        "/prescriptions/",
        params={"encounter_id": encounter["id"]},
        headers=auth_headers,
    )
    assert listing.json() == []


def test_allergy_conflict_override_prescribes_anyway(
    client, auth_headers, patient, encounter
):
    _set_allergies(client, auth_headers, patient, "Penicillin")

    response = client.post(
        "/prescriptions/",
        json=_payload(
            encounter["id"],
            medication_name="Amoxicillin",
            override_allergy_warning=True,
        ),
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["medication_name"] == "Amoxicillin"


def test_unrelated_medication_is_not_blocked(client, auth_headers, patient, encounter):
    _set_allergies(client, auth_headers, patient, "Penicillin")

    response = client.post(
        "/prescriptions/",
        json=_payload(encounter["id"], medication_name="Paracetamol"),
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text


def test_no_recorded_allergy_allows_prescription(
    client, auth_headers, patient, encounter
):
    # The default patient carries "None known", so nothing should be blocked.
    response = client.post(
        "/prescriptions/",
        json=_payload(encounter["id"], medication_name="Amoxicillin"),
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text

