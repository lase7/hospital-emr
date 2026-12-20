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


# --------------------------------------------------------------------------- #
# Clinical decision support: flags on every serialised reading
# --------------------------------------------------------------------------- #
def test_normal_vitals_have_no_flags(client, auth_headers, encounter):
    body = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    assert body["flags"] == []


def test_abnormal_vitals_return_flags(client, auth_headers, encounter):
    body = client.post(
        "/vitals/",
        json=_payload(encounter["id"], spo2=90, bp_systolic=150),
        headers=auth_headers,
    ).json()
    flags = body["flags"]
    assert len(flags) == 2
    by_field = {flag["field"]: flag for flag in flags}
    assert by_field["spo2"]["severity"] == "warning"
    assert by_field["bp_systolic"]["severity"] == "warning"
    # Fields the UI needs to render a badge are present.
    assert {"metric", "label", "message", "value"} <= set(by_field["spo2"])


def test_critical_vitals_are_flagged_critical(client, auth_headers, encounter):
    body = client.post(
        "/vitals/", json=_payload(encounter["id"], spo2=85), headers=auth_headers
    ).json()
    assert body["flags"][0]["severity"] == "critical"


def test_portal_vitals_include_flags(client, portal_setup):
    # The seeded portal chart records normal vitals; assert the field is present
    # so the patient UI can rely on it.
    response = client.get("/portal/vitals", headers=portal_setup["headers_a"])
    assert response.status_code == 200
    assert response.json()
    for record in response.json():
        assert "flags" in record


# --------------------------------------------------------------------------- #
# NEWS2 early-warning score attached to every serialised reading
# --------------------------------------------------------------------------- #
def test_normal_vitals_return_a_low_news2(client, auth_headers, encounter):
    body = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    news2 = body["news2"]
    assert news2["score"] == 0
    assert news2["risk"] == "low"
    assert news2["risk_label"] == "Low"
    assert news2["escalation"] is False


def test_news2_flags_a_partial_reading(client, auth_headers, encounter):
    # The base payload omits respiration rate / consciousness / oxygen.
    body = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    assert body["news2"]["partial"] is True
    assert "respiratory_rate" in body["news2"]["unscored"]


def test_full_news2_parameters_drive_the_score(client, auth_headers, encounter):
    body = client.post(
        "/vitals/",
        json=_payload(
            encounter["id"],
            respiratory_rate=6,  # 3
            on_supplemental_oxygen=True,  # 2
            consciousness="confusion",  # 3
        ),
        headers=auth_headers,
    ).json()
    news2 = body["news2"]
    assert news2["score"] == 8
    assert news2["risk"] == "high"
    assert news2["escalation"] is True
    assert news2["partial"] is False
    assert "critical-care team" in news2["response"]


def test_consciousness_is_normalised(client, auth_headers, encounter):
    body = client.post(
        "/vitals/",
        json=_payload(encounter["id"], consciousness="  ALERT  "),
        headers=auth_headers,
    ).json()
    assert body["consciousness"] == "alert"
    # "alert" scores 0, so it never inflates the aggregate.
    assert next(
        p["score"] for p in body["news2"]["parameters"] if p["key"] == "consciousness"
    ) == 0


def test_invalid_respiratory_rate_is_rejected(client, auth_headers, encounter):
    response = client.post(
        "/vitals/", json=_payload(encounter["id"], respiratory_rate=250), headers=auth_headers
    )
    assert response.status_code == 422


def test_update_recomputes_the_news2(client, auth_headers, encounter):
    created = client.post(
        "/vitals/", json=_payload(encounter["id"]), headers=auth_headers
    ).json()
    assert created["news2"]["risk"] == "low"

    body = client.put(
        f"/vitals/{created['id']}", json={"spo2": 90}, headers=auth_headers
    ).json()
    assert body["news2"]["score"] == 3
    assert body["news2"]["risk"] == "low_medium"
    assert body["news2"]["escalation"] is True


def test_news2_snapshot_is_persisted(client, auth_headers, encounter, db_session):
    import models

    body = client.post(
        "/vitals/",
        json=_payload(encounter["id"], respiratory_rate=6, on_supplemental_oxygen=True),
        headers=auth_headers,
    ).json()
    row = db_session.get(models.Vitals, body["id"])
    # The stored snapshot mirrors the returned breakdown.
    assert row.news2_score == body["news2"]["score"]
    assert row.news2_risk == body["news2"]["risk"]
    assert row.news2_band == body["news2"]["risk"]


