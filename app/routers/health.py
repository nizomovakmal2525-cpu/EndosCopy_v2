from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models_security import SecurityAlert


router = APIRouter(tags=["health"])


@router.get("/health/live")
def live():
    return {"status": "ok"}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ready", "database": "ok"}


@router.post("/internal/alerts/prometheus", status_code=202, include_in_schema=False)
async def receive_prometheus_alerts(request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    alerts = payload.get("alerts", [])
    for item in alerts:
        labels = item.get("labels", {})
        annotations = item.get("annotations", {})
        db.add(
            SecurityAlert(
                alert_type=labels.get("alertname", "PROMETHEUS_ALERT"),
                severity=labels.get("severity", "warning").upper(),
                status=item.get("status", "firing").upper(),
                request_id=getattr(request.state, "request_id", None),
                summary=annotations.get("summary", "Prometheus alert received"),
                details={
                    "labels": labels,
                    "annotations": annotations,
                    "startsAt": item.get("startsAt"),
                    "endsAt": item.get("endsAt"),
                },
            )
        )
    db.commit()
    return {"status": "accepted", "alerts": len(alerts)}
