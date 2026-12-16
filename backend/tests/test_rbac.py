"""Role-based access control tests across every router."""
import pytest
from conftest import ALL_DEMO_ROLES


# --------------------------------------------------------------------------- #
# Authentication is always required
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/patients/"),
        ("get", "/encounters/"),
        ("get", "/vitals/"),
        ("get", "/prescriptions/"),
        ("get", "/lab/"),
        ("get", "/pharmacy/queue"),
        ("get", "/inventory/"),
        ("get", "/users/"),
    ],
)
def test_protected_endpoints_require_auth(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# Patient directory
# --------------------------------------------------------------------------- #
def test_nurse_can_list_patients(client, nurse_headers):
    assert client.get("/patients/", headers=nurse_headers).status_code == 200


def test_lab_tech_can_read_patients(client, lab_tech_headers):
    assert client.get("/patients/", headers=lab_tech_headers).status_code == 200


def test_pharmacist_can_read_patients(client, pharmacist_headers):
    assert client.get("/patients/", headers=pharmacist_headers).status_code == 200


def test_storekeeper_cannot_read_patients(client, storekeeper_headers):
    assert client.get("/patients/", headers=storekeeper_headers).status_code == 403


def test_patient_role_cannot_read_patient_directory(client, patient_headers):
    assert client.get("/patients/", headers=patient_headers).status_code == 403


def test_pharmacist_cannot_create_patient(client, pharmacist_headers):
    payload = {
        "mrn": "MRN-RBAC-1",
        "first_name": "No",
        "last_name": "Access",
        "dob": "1990-01-01",
        "gender": "male",
    }
    assert client.post("/patients/", json=payload, headers=pharmacist_headers).status_code == 403


# --------------------------------------------------------------------------- #
# Clinical write operations
# --------------------------------------------------------------------------- #
def test_nurse_can_open_encounter(client, nurse_headers, patient):
    payload = {"patient_id": patient["id"], "chief_complaint": "Cough"}
    response = client.post("/encounters/", json=payload, headers=nurse_headers)
    assert response.status_code == 201, response.text


def test_lab_tech_cannot_open_encounter(client, lab_tech_headers, patient):
    payload = {"patient_id": patient["id"], "chief_complaint": "Cough"}
    assert (
        client.post("/encounters/", json=payload, headers=lab_tech_headers).status_code == 403
    )


def test_patient_role_cannot_open_encounter(client, patient_headers, patient):
    payload = {"patient_id": patient["id"], "chief_complaint": "Cough"}
    assert (
        client.post("/encounters/", json=payload, headers=patient_headers).status_code == 403
    )


# --------------------------------------------------------------------------- #
# Pharmacy & inventory
# --------------------------------------------------------------------------- #
def test_pharmacist_can_view_pharmacy_queue(client, pharmacist_headers):
    assert client.get("/pharmacy/queue", headers=pharmacist_headers).status_code == 200


def test_doctor_can_view_pharmacy_queue(client, auth_headers):
    assert client.get("/pharmacy/queue", headers=auth_headers).status_code == 200


def test_storekeeper_cannot_view_pharmacy_queue(client, storekeeper_headers):
    assert client.get("/pharmacy/queue", headers=storekeeper_headers).status_code == 403


def test_storekeeper_can_create_inventory(client, storekeeper_headers):
    payload = {
        "name": "Test Bandage",
        "sku": "RBAC-BAND-1",
        "category": "Supplies",
        "quantity_in_stock": 5,
        "reorder_level": 10,
        "unit_price": 0.5,
    }
    response = client.post("/inventory/", json=payload, headers=storekeeper_headers)
    assert response.status_code == 201, response.text


def test_pharmacist_cannot_create_inventory(client, pharmacist_headers):
    payload = {
        "name": "Test Bandage",
        "sku": "RBAC-BAND-2",
        "quantity_in_stock": 5,
    }
    assert (
        client.post("/inventory/", json=payload, headers=pharmacist_headers).status_code == 403
    )


# --------------------------------------------------------------------------- #
# Admin user management
# --------------------------------------------------------------------------- #
def test_super_admin_can_list_users(client, super_admin_headers):
    assert client.get("/users/", headers=super_admin_headers).status_code == 200


def test_doctor_cannot_list_users(client, auth_headers):
    assert client.get("/users/", headers=auth_headers).status_code == 403


def test_pharmacist_cannot_manage_users(client, pharmacist_headers):
    assert client.get("/users/", headers=pharmacist_headers).status_code == 403


def test_every_demo_role_can_login(client, db_session):
    """A regression guard: every seeded role must be able to authenticate."""
    from conftest import create_user, login_headers

    for role in ALL_DEMO_ROLES:
        user = create_user(db_session, role, email=f"rbac-{role}@test.local")
        headers = login_headers(client, user.email)
        assert client.get("/auth/me", headers=headers).json()["role"] == role
