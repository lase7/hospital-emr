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


# --------------------------------------------------------------------------- #
# Clinical-safety guard: drug-drug interactions (DDI)
# --------------------------------------------------------------------------- #
def _prescribe(client, headers, encounter_id, **overrides):
    return client.post(
        "/prescriptions/", json=_payload(encounter_id, **overrides), headers=headers
    )


def test_ddi_conflict_blocks_prescription_with_409(client, auth_headers, encounter):
    # An active anticoagulant is on the patient's list ...
    active = _prescribe(client, auth_headers, encounter["id"], medication_name="Warfarin")
    assert active.status_code == 201, active.text

    # ... so prescribing an NSAID must be blocked with a structured warning.
    response = _prescribe(client, auth_headers, encounter["id"], medication_name="Ibuprofen")
    assert response.status_code == 409, response.text

    detail = response.json()["detail"]
    assert detail["error"] == "drug_interaction"
    assert detail["message"]
    assert len(detail["interactions"]) == 1
    item = detail["interactions"][0]
    assert item["severity"] == "major"
    assert item["new_drug"] == "Ibuprofen"
    assert item["interacting_medication"] == "Warfarin"
    assert item["risk"]

    # The blocked prescription must not have been persisted.
    listing = client.get(
        "/prescriptions/",
        params={"encounter_id": encounter["id"]},
        headers=auth_headers,
    )
    assert [rx["medication_name"] for rx in listing.json()] == ["Warfarin"]


def test_unrelated_medication_is_not_ddi_blocked(client, auth_headers, encounter):
    _prescribe(client, auth_headers, encounter["id"], medication_name="Warfarin")
    response = _prescribe(client, auth_headers, encounter["id"], medication_name="Paracetamol")
    assert response.status_code == 201, response.text


def test_ddi_override_requires_a_justification(client, auth_headers, encounter):
    _prescribe(client, auth_headers, encounter["id"], medication_name="Warfarin")

    # override_ddi with no reason is still blocked.
    missing = _prescribe(
        client, auth_headers, encounter["id"], medication_name="Ibuprofen", override_ddi=True
    )
    assert missing.status_code == 409, missing.text

    # A reason shorter than five characters is not enough.
    too_short = _prescribe(
        client,
        auth_headers,
        encounter["id"],
        medication_name="Ibuprofen",
        override_ddi=True,
        override_ddi_reason="ok",
    )
    assert too_short.status_code == 409, too_short.text


def test_ddi_override_with_reason_prescribes_and_audits(
    client, auth_headers, super_admin_headers, encounter
):
    _prescribe(client, auth_headers, encounter["id"], medication_name="Warfarin")

    response = _prescribe(
        client,
        auth_headers,
        encounter["id"],
        medication_name="Ibuprofen",
        override_ddi=True,
        override_ddi_reason="Short course with PPI cover and INR monitoring",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["ddi_override_reason"] == "Short course with PPI cover and INR monitoring"

    logs = client.get(
        "/audit-logs",
        params={"action": "OVERRIDE_DDI_WARNING"},
        headers=super_admin_headers,
    ).json()
    event = next(log for log in logs if log["target_id"] == str(body["id"]))
    assert event["actor_role"] == "doctor"
    assert event["details"]["reason"] == body["ddi_override_reason"]
    assert event["details"]["interactions"][0]["interacting_medication"] == "Warfarin"


# --------------------------------------------------------------------------- #
# TTO (discharge) medication tagging + pharmacy verification
# --------------------------------------------------------------------------- #
def test_tto_flag_persists_and_pharmacy_can_verify(
    client, auth_headers, pharmacist_headers, encounter
):
    created = _prescribe(
        client, auth_headers, encounter["id"], medication_name="Amoxicillin", is_tto=True
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["is_tto"] is True
    assert body["pharmacy_verified_at"] is None

    verified = client.post(f"/pharmacy/verify/{body['id']}", headers=pharmacist_headers)
    assert verified.status_code == 200, verified.text
    stamp = verified.json()["pharmacy_verified_at"]
    assert stamp is not None

    # Verification is idempotent (the original stamp is preserved).
    again = client.post(f"/pharmacy/verify/{body['id']}", headers=pharmacist_headers)
    assert again.json()["pharmacy_verified_at"] == stamp


def test_update_can_toggle_tto(client, auth_headers, encounter):
    created = _prescribe(client, auth_headers, encounter["id"]).json()
    assert created["is_tto"] is False

    response = client.put(
        f"/prescriptions/{created['id']}", json={"is_tto": True}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_tto"] is True

