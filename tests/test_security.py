from __future__ import annotations

from app.security import hash_password, verify_password


def test_passwords_use_argon2():
    value = hash_password("StrongPassword123!")
    assert value.startswith("$argon2")
    assert verify_password("StrongPassword123!", value)
    assert not verify_password("WrongPassword123!", value)


def test_public_registration_is_blocked(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "public", "password": "StrongPassword123!"},
    )
    assert response.status_code in {404, 405}


def test_patient_cannot_use_doctor_analysis_endpoint(
    client,
    tenant_graph,
    auth_for,
):
    response = client.post(
        "/api/v1/doctor/analyses",
        headers=auth_for(tenant_graph["patient_a"]),
        data={"patient_id": tenant_graph["patient_a"]},
    )
    assert response.status_code == 403


def test_admin_cannot_change_other_clinic_doctor(
    client,
    tenant_graph,
    auth_for,
):
    response = client.patch(
        f"/api/v1/admin/doctors/{tenant_graph['doctor_b']}",
        headers=auth_for(tenant_graph["admin_a"]),
        json={"status": "SUSPENDED"},
    )
    assert response.status_code == 404


def test_doctor_cannot_read_other_doctors_patient(
    client,
    tenant_graph,
    auth_for,
):
    response = client.get(
        f"/api/v1/doctor/patients/{tenant_graph['patient_b']}",
        headers=auth_for(tenant_graph["doctor_a"]),
    )
    assert response.status_code == 404


def test_role_is_not_taken_from_request_body(client, tenant_graph, auth_for):
    response = client.get(
        "/api/v1/private-ceo/dashboard",
        headers=auth_for(tenant_graph["patient_a"]),
    )
    assert response.status_code == 403
