"""Tests for the /users admin management router."""
from conftest import DEFAULT_PASSWORD


def _payload(**overrides):
    data = {
        "full_name": "New Pharmacist",
        "email": "new.pharmacist@hospital.local",
        "role": "pharmacist",
        "password": "secret123",
    }
    data.update(overrides)
    return data


def test_list_users(client, super_admin_headers):
    response = client.get("/users/", headers=super_admin_headers)
    assert response.status_code == 200
    emails = [u["email"] for u in response.json()]
    assert "super_admin@test.local" in emails


def test_list_roles(client, super_admin_headers):
    response = client.get("/users/roles", headers=super_admin_headers)
    assert response.status_code == 200
    roles = response.json()["roles"]
    for expected in ["super_admin", "doctor", "nurse", "pharmacist", "lab_tech", "storekeeper", "patient"]:
        assert expected in roles


def test_create_user_and_login(client, super_admin_headers):
    response = client.post("/users/", json=_payload(), headers=super_admin_headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "pharmacist"
    assert "hashed_password" not in body

    login = client.post(
        "/auth/login",
        data={"username": _payload()["email"], "password": "secret123"},
    )
    assert login.status_code == 200


def test_create_user_duplicate_email(client, super_admin_headers):
    client.post("/users/", json=_payload(), headers=super_admin_headers)
    response = client.post("/users/", json=_payload(), headers=super_admin_headers)
    assert response.status_code == 409


def test_create_user_rejects_short_password(client, super_admin_headers):
    response = client.post(
        "/users/", json=_payload(password="short"), headers=super_admin_headers
    )
    assert response.status_code == 422


def test_create_user_rejects_unknown_role(client, super_admin_headers):
    response = client.post(
        "/users/", json=_payload(role="wizard"), headers=super_admin_headers
    )
    assert response.status_code == 422


def test_update_user_role_and_password(client, super_admin_headers):
    created = client.post("/users/", json=_payload(), headers=super_admin_headers).json()
    response = client.put(
        f"/users/{created['id']}",
        json={"role": "lab_tech", "password": "brandnew123"},
        headers=super_admin_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "lab_tech"

    login = client.post(
        "/auth/login",
        data={"username": created["email"], "password": "brandnew123"},
    )
    assert login.status_code == 200


def test_deactivate_user_blocks_login(client, super_admin_headers):
    created = client.post("/users/", json=_payload(), headers=super_admin_headers).json()
    client.put(f"/users/{created['id']}", json={"is_active": False}, headers=super_admin_headers)

    login = client.post(
        "/auth/login",
        data={"username": created["email"], "password": "secret123"},
    )
    assert login.status_code == 200  # credentials are valid...
    token = login.json()["access_token"]
    # ...but the token is refused because the account is disabled.
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 403


def test_cannot_delete_self(client, super_admin_headers, db_session):
    from conftest import create_user

    me = create_user(db_session, "super_admin", email="self-delete@test.local")
    headers = {
        "Authorization": "Bearer "
        + client.post(
            "/auth/login", data={"username": me.email, "password": DEFAULT_PASSWORD}
        ).json()["access_token"]
    }
    assert client.delete(f"/users/{me.id}", headers=headers).status_code == 400


def test_delete_user(client, super_admin_headers):
    created = client.post("/users/", json=_payload(), headers=super_admin_headers).json()
    assert client.delete(f"/users/{created['id']}", headers=super_admin_headers).status_code == 204
    assert client.get("/users/", headers=super_admin_headers).json()
    response = client.put(
        f"/users/{created['id']}", json={"full_name": "x"}, headers=super_admin_headers
    )
    assert response.status_code == 404


def test_doctor_cannot_access_user_admin(client, auth_headers):
    assert client.get("/users/", headers=auth_headers).status_code == 403
