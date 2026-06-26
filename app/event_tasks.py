from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.models_quality import DomainEvent
from app.tasks import celery_app


@celery_app.task
def process_domain_events(limit: int = 100) -> int:
    processed = 0
    with SessionLocal() as db:
        rows = db.scalars(
            select(DomainEvent)
            .where(DomainEvent.status == "PENDING")
            .order_by(DomainEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            try:
                # Handlers can be extracted into notification, audit or integration services.
                row.status = "PROCESSED"
                row.processed_at = datetime.now(timezone.utc)
                processed += 1
            except Exception as exc:
                row.status = "FAILED"
                row.attempt_count += 1
                row.last_error = str(exc)[:1000]
        db.commit()
    return processed
