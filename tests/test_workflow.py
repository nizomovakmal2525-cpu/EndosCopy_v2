from __future__ import annotations


def test_account_creation_chain(client, tenant_graph, auth_for):
    clinic_response = client.post(
        "/api/v1/private-ceo/clinics",
        headers=auth_for(tenant_graph["ceo"]),
        json={"name": "Workflow Clinic"},
    )
    assert clinic_response.status_code == 201
    clinic_id = clinic_response.json()["id"]

    admin_response = client.post(
        f"/api/v1/private-ceo/clinics/{clinic_id}/admins",
        headers=auth_for(tenant_graph["ceo"]),
        json={
            "username": "workflow_admin",
            "full_name": "Workflow Admin",
            "email": "workflow-admin@example.com",
            "phone": None,
            "temporary_password": "TemporaryAdmin123!",
            "external_id": None,
        },
    )
    assert admin_response.status_code == 201
    admin_id = admin_response.json()["id"]

    doctor_response = client.post(
        "/api/v1/admin/doctors",
        headers=auth_for(admin_id),
        json={
            "username": "workflow_doctor",
            "full_name": "Workflow Doctor",
            "email": "workflow-doctor@example.com",
            "phone": None,
            "temporary_password": "TemporaryDoctor123!",
            "external_id": None,
            "speciality": "Gastroenterology",
            "license_number": "TEST-001",
            "experience_years": 5,
        },
    )
    assert doctor_response.status_code == 201
    doctor_id = doctor_response.json()["id"]

    patient_response = client.post(
        "/api/v1/doctor/patients",
        headers=auth_for(doctor_id),
        json={
            "username": "workflow_patient",
            "full_name": "Workflow Patient",
            "email": "workflow-patient@example.com",
            "phone": None,
            "temporary_password": "TemporaryPatient123!",
            "external_id": None,
            "diagnosis_group": "Pilot",
            "treatment_started_at": "2026-06-25",
        },
    )
    assert patient_response.status_code == 201
    assert patient_response.json()["role"] == "PATIENT"
