from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Notification
from app.models_quality import AISafetyEvent, DomainEvent


def test_emergency_ai_advice_notifies_doctor(client, tenant_graph, auth_for):
    response = client.post(
        "/api/v1/patient/ai-advice",
        headers=auth_for(tenant_graph["patient_a"]),
        json={"question": "Qon qusyapman va nafas ololmayapman"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["urgency"] == "HIGH"
    assert body["doctor_notified"] is True
    with SessionLocal() as db:
        notification = db.scalar(
            select(Notification).where(Notification.user_id == tenant_graph["doctor_a"])
        )
        safety = db.scalar(select(AISafetyEvent))
        event = db.scalar(
            select(DomainEvent).where(
                DomainEvent.event_type == "PATIENT_USED_AI_ADVICE"
            )
        )
        assert notification is not None
        assert safety is not None
        assert event is not None


def test_normal_ai_advice_contains_disclaimer(client, tenant_graph, auth_for):
    response = client.post(
        "/api/v1/patient/ai-advice",
        headers=auth_for(tenant_graph["patient_a"]),
        json={"question": "Ovqatlanish bo'yicha umumiy maslahat bering"},
    )
    assert response.status_code == 200
    assert "shifokor" in response.json()["doctor_disclaimer"].lower()
