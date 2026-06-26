from __future__ import annotations

import pytest

from app.db import SessionLocal
from app.models import EntityStatus, Role, User
from app.security import hash_password, validate_password_strength
from app.security_controls import limiter


def test_sql_injection_payload_is_treated_as_data(client):
    limiter.reset_for_tests()
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "' OR 1=1 --", "password": "WrongPassword123!"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication failed"


def test_search_sql_injection_payload_does_not_escape_query(
    client, tenant_graph, auth_for
):
    response = client.get(
        "/api/v1/doctor/patients",
        headers=auth_for(tenant_graph["doctor_a"]),
        params={"search": "%' OR 1=1 --"},
    )
    assert response.status_code == 200
    assert response.json() == []


def test_list_limit_is_bounded(client, tenant_graph, auth_for):
    response = client.get(
        "/api/v1/doctor/patients",
        headers=auth_for(tenant_graph["doctor_a"]),
        params={"limit": 101},
    )
    assert response.status_code == 422


def test_cookie_authenticated_write_requires_csrf(
    client, tenant_graph, auth_for
):
    header = auth_for(tenant_graph["patient_a"])
    client.cookies.set("access_token", header["Authorization"].split(" ", 1)[1])
    client.cookies.delete("csrf_token")
    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF validation failed"


def test_destructive_admin_action_requires_recent_reauthentication(
    client, tenant_graph, auth_for
):
    response = client.delete(
        f"/api/v1/admin/doctors/{tenant_graph['doctor_a']}",
        headers=auth_for(tenant_graph["admin_a"]),
    )
    assert response.status_code == 428


def test_login_is_throttled_by_ip_and_account(client):
    limiter.reset_for_tests()
    with SessionLocal() as db:
        db.add(
            User(
                username="brute_target",
                full_name="Brute Target",
                password_hash=hash_password("StrongPassword123!"),
                role=Role.PATIENT,
                status=EntityStatus.ACTIVE,
                force_password_change=False,
            )
        )
        db.commit()
    for _ in range(10):
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "brute_target", "password": "WrongPassword123!"},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Authentication failed"
    blocked = client.post(
        "/api/v1/auth/login",
        json={"username": "brute_target", "password": "WrongPassword123!"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_password_rejects_personal_identity_data():
    with pytest.raises(ValueError, match="identity"):
        validate_password_strength(
            "AzizaSecure123!",
            username="aziza",
            full_name="Aziza Karimova",
        )
