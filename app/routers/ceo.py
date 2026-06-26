from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.dependencies import CEOUser, ReauthenticatedUser
from app.models import (
    AIRequest,
    AuditLog,
    Clinic,
    ClinicAPIKey,
    ClinicFeature,
    ClinicIntegration,
    EntityStatus,
    NewsArticle,
    Role,
    User,
)
from app.models_security import SecurityAlert
from app.schemas import (
    APIKeyCreate,
    APIKeyCreated,
    AccountCreate,
    AccountCreated,
    ClinicCreate,
    ClinicOut,
    ClinicUpdate,
    FeatureUpdate,
    IntegrationSettingsUpdate,
    NewsCreate,
    NewsOut,
    StatusUpdate,
    UserOut,
)
from app.services import (
    aggregate_counts,
    audit,
    create_account,
    random_api_key,
    seed_clinic_defaults,
)


settings = get_settings()
router = APIRouter(prefix=settings.ceo_api_prefix, tags=["ceo"])


def require_ceo_mfa(user: CEOUser) -> User:
    if settings.app_env == "production" and not user.mfa_enabled:
        raise HTTPException(status_code=428, detail="CEO MFA setup is required")
    return user


CEO = Depends(require_ceo_mfa)


@router.get("/dashboard")
def dashboard(user: User = CEO, db: Session = Depends(get_db)):
    return {
        "clinics": db.scalar(
            select(func.count(Clinic.id)).where(Clinic.deleted_at.is_(None))
        )
        or 0,
        "users": aggregate_counts(db),
        "ai_requests": db.scalar(select(func.count(AIRequest.id))) or 0,
        "failed_ai_requests": db.scalar(
            select(func.count(AIRequest.id)).where(AIRequest.status == "FAILED")
        )
        or 0,
        "security_events": db.scalar(
            select(func.count(SecurityAlert.id)).where(SecurityAlert.status == "OPEN")
        )
        or 0,
    }


@router.post("/clinics", response_model=ClinicOut, status_code=201)
def create_clinic(
    payload: ClinicCreate, user: User = CEO, db: Session = Depends(get_db)
):
    clinic = Clinic(**payload.model_dump(), created_by=user.id)
    db.add(clinic)
    db.flush()
    seed_clinic_defaults(db, clinic.id)
    audit(
        db,
        actor=user,
        action="CEO_CREATED_CLINIC",
        target_type="clinic",
        target_id=clinic.id,
    )
    db.commit()
    db.refresh(clinic)
    return clinic


@router.get("/clinics", response_model=list[ClinicOut])
def list_clinics(
    user: User = CEO,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
    search: str | None = Query(None, max_length=100),
    sort: str = Query("name", pattern=r"^(name|created_at|status)$"),
    direction: str = Query("asc", pattern=r"^(asc|desc)$"),
):
    statement = select(Clinic).where(Clinic.deleted_at.is_(None))
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(Clinic.name.ilike(term), Clinic.email.ilike(term))
        )
    sort_columns = {
        "name": Clinic.name,
        "created_at": Clinic.created_at,
        "status": Clinic.status,
    }
    sort_column = sort_columns[sort]
    ordering = desc(sort_column) if direction == "desc" else asc(sort_column)
    return db.scalars(statement.order_by(ordering).offset(offset).limit(limit)).all()


@router.patch("/clinics/{clinic_id}", response_model=ClinicOut)
def update_clinic(
    clinic_id: int,
    payload: ClinicUpdate,
    user: User = CEO,
    db: Session = Depends(get_db),
):
    clinic = db.get(Clinic, clinic_id)
    if not clinic or clinic.deleted_at:
        raise HTTPException(status_code=404, detail="Clinic not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(clinic, key, value)
    audit(
        db,
        actor=user,
        action="CEO_UPDATED_CLINIC",
        target_type="clinic",
        target_id=clinic.id,
    )
    db.commit()
    db.refresh(clinic)
    return clinic


@router.delete("/clinics/{clinic_id}", status_code=204)
def archive_clinic(
    clinic_id: int,
    user: User = CEO,
    reauthenticated: ReauthenticatedUser = None,
    db: Session = Depends(get_db),
):
    if not reauthenticated or reauthenticated.id != user.id:
        raise HTTPException(status_code=403, detail="Re-authentication token mismatch")
    clinic = db.get(Clinic, clinic_id)
    if not clinic or clinic.deleted_at:
        raise HTTPException(status_code=404, detail="Clinic not found")
    clinic.status = EntityStatus.ARCHIVED
    clinic.deleted_at = datetime.now(timezone.utc)
    audit(
        db,
        actor=user,
        action="CEO_ARCHIVED_CLINIC",
        target_type="clinic",
        target_id=clinic.id,
    )
    db.commit()


@router.post(
    "/clinics/{clinic_id}/admins", response_model=AccountCreated, status_code=201
)
def create_admin(
    clinic_id: int,
    payload: AccountCreate,
    user: User = CEO,
    db: Session = Depends(get_db),
):
    clinic = db.get(Clinic, clinic_id)
    if not clinic or clinic.status != EntityStatus.ACTIVE:
        raise HTTPException(status_code=404, detail="Active clinic not found")
    account, password = create_account(
        db,
        actor=user,
        role=Role.CLINIC_ADMIN,
        clinic_id=clinic_id,
        **payload.model_dump(),
    )
    db.commit()
    return AccountCreated(
        id=account.id,
        username=account.username,
        role=account.role,
        temporary_password=password,
        password_expires_at=account.temporary_password_expires_at,
    )


@router.get("/clinics/{clinic_id}/admins", response_model=list[UserOut])
def list_admins(
    clinic_id: int,
    user: User = CEO,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
):
    return db.scalars(
        select(User)
        .where(
            User.clinic_id == clinic_id,
            User.role == Role.CLINIC_ADMIN,
            User.deleted_at.is_(None),
        )
        .order_by(User.full_name)
        .offset(offset)
        .limit(limit)
    ).all()


@router.patch("/admins/{admin_id}", response_model=UserOut)
def update_admin_status(
    admin_id: int,
    payload: StatusUpdate,
    user: User = CEO,
    db: Session = Depends(get_db),
):
    admin = db.get(User, admin_id)
    if not admin or admin.role != Role.CLINIC_ADMIN:
        raise HTTPException(status_code=404, detail="Clinic admin not found")
    admin.status = payload.status
    audit(
        db,
        actor=user,
        action="CEO_UPDATED_ADMIN",
        target_type="user",
        target_id=admin.id,
    )
    db.commit()
    return admin


@router.post("/news", response_model=NewsOut, status_code=201)
def create_news(payload: NewsCreate, user: User = CEO, db: Session = Depends(get_db)):
    article = NewsArticle(**payload.model_dump(), created_by=user.id)
    if article.status == "PUBLISHED":
        article.published_at = datetime.now(timezone.utc)
    db.add(article)
    audit(db, actor=user, action="CEO_CREATED_NEWS", target_type="news")
    db.commit()
    db.refresh(article)
    return article


@router.get("/news", response_model=list[NewsOut])
def list_news(
    user: User = CEO,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
):
    return db.scalars(
        select(NewsArticle)
        .order_by(NewsArticle.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()


@router.delete("/news/{news_id}", status_code=204)
def delete_news(
    news_id: int,
    user: User = CEO,
    reauthenticated: ReauthenticatedUser = None,
    db: Session = Depends(get_db),
):
    if not reauthenticated or reauthenticated.id != user.id:
        raise HTTPException(status_code=403, detail="Re-authentication token mismatch")
    article = db.get(NewsArticle, news_id)
    if not article:
        raise HTTPException(status_code=404, detail="News article not found")
    db.delete(article)
    audit(
        db, actor=user, action="CEO_DELETED_NEWS", target_type="news", target_id=news_id
    )
    db.commit()


@router.get("/clinics/{clinic_id}/logs")
def clinic_logs(
    clinic_id: int,
    user: User = CEO,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=100000),
):
    return db.scalars(
        select(AuditLog)
        .where(AuditLog.clinic_id == clinic_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()


@router.get("/clinics/{clinic_id}/ai-metrics")
def ai_metrics(clinic_id: int, user: User = CEO, db: Session = Depends(get_db)):
    total = (
        db.scalar(
            select(func.count(AIRequest.id)).where(AIRequest.clinic_id == clinic_id)
        )
        or 0
    )
    success = (
        db.scalar(
            select(func.count(AIRequest.id)).where(
                AIRequest.clinic_id == clinic_id, AIRequest.status == "SUCCESS"
            )
        )
        or 0
    )
    failed = (
        db.scalar(
            select(func.count(AIRequest.id)).where(
                AIRequest.clinic_id == clinic_id, AIRequest.status == "FAILED"
            )
        )
        or 0
    )
    latency = db.scalar(
        select(func.avg(AIRequest.latency_ms)).where(AIRequest.clinic_id == clinic_id)
    )
    return {
        "total": total,
        "success": success,
        "failed": failed,
        "average_latency_ms": latency or 0,
    }


@router.get("/security-events")
def security_events(
    user: User = CEO,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=100000),
):
    alerts = db.scalars(
        select(SecurityAlert)
        .order_by(SecurityAlert.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        {
            "id": item.id,
            "created_at": item.created_at,
            "action": item.alert_type,
            "actor_role": "SYSTEM",
            "target_type": "security_alert",
            "status": item.severity,
            "summary": item.summary,
        }
        for item in alerts
    ]


@router.put("/clinics/{clinic_id}/integration")
def update_integration(
    clinic_id: int,
    payload: IntegrationSettingsUpdate,
    user: User = CEO,
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(ClinicIntegration).where(ClinicIntegration.clinic_id == clinic_id)
    )
    if not row:
        row = ClinicIntegration(clinic_id=clinic_id)
        db.add(row)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    audit(
        db,
        actor=user,
        action="CEO_UPDATED_INTEGRATION",
        target_type="clinic",
        target_id=clinic_id,
    )
    db.commit()
    return payload


@router.post(
    "/clinics/{clinic_id}/api-keys", response_model=APIKeyCreated, status_code=201
)
def create_api_key(
    clinic_id: int,
    payload: APIKeyCreate,
    user: User = CEO,
    db: Session = Depends(get_db),
):
    raw_key = random_api_key()
    row = ClinicAPIKey(
        clinic_id=clinic_id,
        key_prefix=raw_key[:12],
        key_hash=hashlib.sha256(raw_key.encode()).hexdigest(),
        name=payload.name,
        scopes=payload.scopes,
        expires_at=payload.expires_at,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        actor=user,
        action="CEO_CREATED_API_KEY",
        target_type="api_key",
        target_id=row.id,
    )
    db.commit()
    return APIKeyCreated(
        id=row.id, api_key=raw_key, key_prefix=row.key_prefix, scopes=row.scopes
    )


@router.put("/clinics/{clinic_id}/features")
def update_feature(
    clinic_id: int,
    payload: FeatureUpdate,
    user: User = CEO,
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(ClinicFeature).where(
            ClinicFeature.clinic_id == clinic_id,
            ClinicFeature.feature_name == payload.feature_name,
        )
    )
    if row:
        row.enabled = payload.enabled
    else:
        db.add(ClinicFeature(clinic_id=clinic_id, **payload.model_dump()))
    audit(
        db,
        actor=user,
        action="CEO_UPDATED_FEATURE",
        target_type="clinic",
        target_id=clinic_id,
    )
    db.commit()
    return payload
