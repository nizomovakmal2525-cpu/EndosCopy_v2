from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AuditLog,
    ChatConversation,
    ClinicFeature,
    ClinicIntegration,
    DoctorPatient,
    EntityStatus,
    Notification,
    Role,
    SubscriptionPlan,
    User,
)
from app.security import generate_temporary_password, hash_password


settings = get_settings()
EMERGENCY_TERMS = {
    "qon qusyapman",
    "qon qusish",
    "qora axlat",
    "kuchli qorin og",
    "hushim ket",
    "nafas ololmay",
    "severe bleeding",
    "vomiting blood",
    "can't breathe",
}


def audit(
    db: Session,
    *,
    action: str,
    actor: User | None = None,
    clinic_id: int | None = None,
    target_type: str | None = None,
    target_id: str | int | None = None,
    status_value: str = "SUCCESS",
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    previous = db.scalar(select(AuditLog).order_by(AuditLog.id.desc()).limit(1))
    created_at = datetime.now(timezone.utc)
    payload = {
        "clinic_id": clinic_id
        if clinic_id is not None
        else (actor.clinic_id if actor else None),
        "actor_id": actor.id if actor else None,
        "actor_role": actor.role.value if actor else None,
        "action": action,
        "target_type": target_type,
        "target_id": str(target_id) if target_id is not None else None,
        "status": status_value,
        "details": details or {},
        "created_at": created_at.isoformat(),
        "previous_hash": previous.record_hash if previous else None,
    }
    record_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    row = AuditLog(
        clinic_id=payload["clinic_id"],
        actor_id=payload["actor_id"],
        actor_role=payload["actor_role"],
        action=action,
        target_type=target_type,
        target_id=payload["target_id"],
        ip_address=ip_address,
        user_agent=user_agent,
        status=status_value,
        details=details or {},
        previous_hash=payload["previous_hash"],
        record_hash=record_hash,
        created_at=created_at,
    )
    db.add(row)
    return row


def ensure_bootstrap_data(db: Session) -> None:
    if not db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.name == "Pilot")):
        db.add(
            SubscriptionPlan(
                name="Pilot",
                doctor_limit=10,
                patient_limit=500,
                monthly_ai_limit=1000,
                storage_limit_bytes=20 * 1024**3,
            )
        )
    if settings.ceo_password and not db.scalar(
        select(User).where(User.role == Role.CEO)
    ):
        ceo = User(
            username=settings.ceo_username,
            full_name="Chief Executive Officer",
            email=settings.ceo_email or None,
            password_hash=hash_password(
                settings.ceo_password,
                username=settings.ceo_username,
                full_name="Chief Executive Officer",
                email=settings.ceo_email or None,
            ),
            role=Role.CEO,
            status=EntityStatus.ACTIVE,
            force_password_change=True,
            temporary_password_expires_at=datetime.now(timezone.utc)
            + timedelta(hours=24),
        )
        db.add(ceo)
        db.flush()
        audit(
            db,
            action="SYSTEM_CREATED_CEO",
            actor=ceo,
            target_type="user",
            target_id=ceo.id,
        )
    db.commit()


def create_account(
    db: Session,
    *,
    actor: User,
    role: Role,
    clinic_id: int | None,
    username: str,
    full_name: str,
    email: str | None,
    phone: str | None,
    temporary_password: str | None = None,
    external_id: str | None = None,
) -> tuple[User, str]:
    password = temporary_password or generate_temporary_password()
    normalized_username = username.lower().strip()
    normalized_name = full_name.strip()
    normalized_email = email.lower().strip() if email else None
    try:
        password_hash = hash_password(
            password,
            username=normalized_username,
            full_name=normalized_name,
            email=normalized_email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
    user = User(
        clinic_id=clinic_id,
        username=normalized_username,
        full_name=normalized_name,
        email=normalized_email,
        phone=phone,
        password_hash=password_hash,
        role=role,
        status=EntityStatus.ACTIVE,
        force_password_change=True,
        temporary_password_expires_at=expires_at,
        created_by=actor.id,
        external_id=external_id,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Username, email or external ID already exists"
        ) from exc
    audit(
        db,
        actor=actor,
        action=f"{actor.role.value}_CREATED_{role.value}",
        target_type="user",
        target_id=user.id,
        clinic_id=clinic_id,
    )
    return user, password


def reset_password(
    db: Session, actor: User, target: User, password: str | None = None
) -> str:
    value = password or generate_temporary_password()
    try:
        target.password_hash = hash_password(
            value,
            username=target.username,
            full_name=target.full_name,
            email=target.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    target.force_password_change = True
    target.temporary_password_expires_at = datetime.now(timezone.utc) + timedelta(
        hours=24
    )
    target.failed_login_count = 0
    target.locked_until = None
    audit(
        db,
        actor=actor,
        action="PASSWORD_RESET",
        target_type="user",
        target_id=target.id,
        clinic_id=target.clinic_id,
    )
    return value


def assert_same_clinic(actor: User, clinic_id: int | None) -> None:
    if actor.role != Role.CEO and actor.clinic_id != clinic_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cross-clinic access denied"
        )


def get_doctor_patient(db: Session, doctor_id: int, patient_id: int) -> DoctorPatient:
    link = db.scalar(
        select(DoctorPatient).where(
            DoctorPatient.doctor_id == doctor_id,
            DoctorPatient.patient_id == patient_id,
            DoctorPatient.status == EntityStatus.ACTIVE,
        )
    )
    if not link:
        raise HTTPException(
            status_code=404, detail="Patient is not assigned to this doctor"
        )
    return link


def get_or_create_conversation(db: Session, link: DoctorPatient) -> ChatConversation:
    conversation = db.scalar(
        select(ChatConversation).where(
            ChatConversation.doctor_id == link.doctor_id,
            ChatConversation.patient_id == link.patient_id,
        )
    )
    if not conversation:
        conversation = ChatConversation(
            clinic_id=link.clinic_id,
            doctor_id=link.doctor_id,
            patient_id=link.patient_id,
        )
        db.add(conversation)
        db.flush()
    return conversation


def detect_emergency(text: str) -> bool:
    normalized = text.casefold()
    return any(term in normalized for term in EMERGENCY_TERMS)


def notify_doctor_emergency(db: Session, link: DoctorPatient, body: str) -> None:
    db.add(
        Notification(
            clinic_id=link.clinic_id,
            user_id=link.doctor_id,
            level="HIGH",
            title="Shoshilinch bemor xabari",
            body=body[:500],
        )
    )


def feature_enabled(
    db: Session, clinic_id: int, feature_name: str, default: bool = False
) -> bool:
    row = db.scalar(
        select(ClinicFeature).where(
            ClinicFeature.clinic_id == clinic_id,
            ClinicFeature.feature_name == feature_name,
        )
    )
    return row.enabled if row else default


def seed_clinic_defaults(db: Session, clinic_id: int) -> None:
    for name, enabled in {
        "patient_ai_chat": True,
        "doctor_ai_analysis": True,
        "external_api": False,
        "webhook": False,
        "sso": False,
    }.items():
        db.add(ClinicFeature(clinic_id=clinic_id, feature_name=name, enabled=enabled))
    db.add(
        ClinicIntegration(
            clinic_id=clinic_id, mode="STANDALONE", api_enabled=False, allowed_ips=[]
        )
    )


def random_api_key() -> str:
    return f"esk_{secrets.token_urlsafe(32)}"


def aggregate_counts(db: Session, clinic_id: int | None = None) -> dict[str, int]:
    filters = [User.deleted_at.is_(None)]
    if clinic_id is not None:
        filters.append(User.clinic_id == clinic_id)
    rows = db.execute(
        select(User.role, func.count(User.id)).where(*filters).group_by(User.role)
    ).all()
    return {role.value: count for role, count in rows}
