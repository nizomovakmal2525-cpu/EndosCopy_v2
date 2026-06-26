from __future__ import annotations

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.models import AuditLog
from app.models_quality import DomainEvent


@event.listens_for(Session, "before_flush")
def audit_to_domain_event(session: Session, flush_context, instances) -> None:
    existing = {
        (item.event_type, item.aggregate_type, item.aggregate_id)
        for item in session.new
        if isinstance(item, DomainEvent)
    }
    next_id = None
    if session.get_bind().dialect.name == "sqlite":
        next_id = (session.scalar(select(func.max(DomainEvent.id))) or 0) + 1
    for item in list(session.new):
        if not isinstance(item, AuditLog):
            continue
        key = (item.action, item.target_type, item.target_id)
        if key in existing:
            continue
        domain_event = DomainEvent(
            event_type=item.action,
            aggregate_type=item.target_type,
            aggregate_id=item.target_id,
            clinic_id=item.clinic_id,
            actor_id=item.actor_id,
            payload=item.details or {},
        )
        if next_id is not None:
            domain_event.id = next_id
            next_id += 1
        session.add(domain_event)
