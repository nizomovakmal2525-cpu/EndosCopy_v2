from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    Analysis,
    ClinicAPIKey,
    ClinicIntegration,
    DoctorPatient,
    EntityStatus,
    ExternalMapping,
    ImageAsset,
    Role,
    User,
    WebhookEvent,
)
from app.models_integration import IntegrationLog
from app.schemas import ExternalPatientCreate
from app.security_controls import enforce_rate_limit
from app.services import create_account, feature_enabled, get_doctor_patient
from app.storage import storage, validate_image_upload
from app.tasks import run_doctor_analysis


router = APIRouter(prefix="/integration", tags=["integration"])


class IntegrationPrincipal:
    def __init__(self, clinic_id: int, key_id: int, scopes: set[str]):
        self.clinic_id = clinic_id
        self.key_id = key_id
        self.scopes = scopes


class DoctorMappingCreate(BaseModel):
    internal_doctor_id: int
    external_doctor_id: str = Field(min_length=1, max_length=255)
    source_system: str = Field(default="clinic_api", min_length=1, max_length=100)


class WebhookSettings(BaseModel):
    webhook_url: HttpUrl


def principal(
    request: Request,
    db: Session = Depends(get_db),
    x_api_key: Annotated[str | None, Header()] = None,
) -> IntegrationPrincipal:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="X-API-Key is required")
    enforce_rate_limit(
        request,
        scope="integration-api-key",
        limit=600,
        window_seconds=60,
        identity=hashlib.sha256(x_api_key.encode()).hexdigest(),
    )
    digest = hashlib.sha256(x_api_key.encode()).hexdigest()
    key = db.scalar(
        select(ClinicAPIKey).where(
            ClinicAPIKey.key_hash == digest,
            ClinicAPIKey.revoked_at.is_(None),
        )
    )
    if not key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    if key.expires_at:
        expires = key.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="API key expired")
    config = db.scalar(
        select(ClinicIntegration).where(ClinicIntegration.clinic_id == key.clinic_id)
    )
    if (
        not config
        or not config.api_enabled
        or not feature_enabled(db, key.clinic_id, "external_api")
    ):
        raise HTTPException(
            status_code=403, detail="Integration API is not enabled for this clinic"
        )
    if (
        config.allowed_ips
        and request.client
        and request.client.host not in config.allowed_ips
    ):
        raise HTTPException(status_code=403, detail="Source IP is not allowed")
    key.last_used_at = datetime.now(timezone.utc)
    db.commit()
    return IntegrationPrincipal(key.clinic_id, key.id, set(key.scopes or []))


def require_scope(scope: str):
    def dependency(value: IntegrationPrincipal = Depends(principal)):
        if scope not in value.scopes:
            raise HTTPException(status_code=403, detail=f"Missing API scope: {scope}")
        return value

    return dependency


def add_integration_log(
    db: Session,
    request: Request,
    value: IntegrationPrincipal,
    started: float,
    status_code: int,
    error_code: str | None = None,
) -> None:
    db.add(
        IntegrationLog(
            clinic_id=value.clinic_id,
            api_key_id=value.key_id,
            request_id=getattr(request.state, "request_id", None),
            method=request.method,
            path=request.url.path,
            status_code=status_code,
            latency_ms=max(0, round((time.perf_counter() - started) * 1000)),
            ip_address=request.client.host if request.client else None,
            error_code=error_code,
        )
    )


def mapping(
    db: Session,
    *,
    clinic_id: int,
    entity_type: str,
    external_id: str,
) -> ExternalMapping:
    row = db.scalar(
        select(ExternalMapping).where(
            ExternalMapping.clinic_id == clinic_id,
            ExternalMapping.entity_type == entity_type,
            ExternalMapping.external_id == external_id,
        )
    )
    if not row:
        raise HTTPException(
            status_code=404, detail=f"External {entity_type.lower()} mapping not found"
        )
    return row


@router.get("/doctors")
def list_doctors(
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("doctors:read")),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
):
    started = time.perf_counter()
    rows = db.execute(
        select(User, ExternalMapping.external_id)
        .outerjoin(
            ExternalMapping,
            (ExternalMapping.clinic_id == User.clinic_id)
            & (ExternalMapping.entity_type == "DOCTOR")
            & (ExternalMapping.internal_id == User.id),
        )
        .where(
            User.clinic_id == value.clinic_id,
            User.role == Role.DOCTOR,
            User.deleted_at.is_(None),
        )
        .order_by(User.full_name)
        .offset(offset)
        .limit(limit)
    ).all()
    add_integration_log(db, request, value, started, 200)
    db.commit()
    return [
        {
            "endoscan_doctor_id": doctor.id,
            "external_doctor_id": external_id,
            "full_name": doctor.full_name,
            "status": doctor.status,
        }
        for doctor, external_id in rows
    ]


@router.post("/doctors/mappings", status_code=201)
def create_doctor_mapping(
    payload: DoctorMappingCreate,
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("doctors:write")),
    db: Session = Depends(get_db),
):
    started = time.perf_counter()
    doctor = db.get(User, payload.internal_doctor_id)
    if (
        not doctor
        or doctor.clinic_id != value.clinic_id
        or doctor.role != Role.DOCTOR
        or doctor.deleted_at
    ):
        raise HTTPException(status_code=404, detail="Doctor not found")
    existing = db.scalar(
        select(ExternalMapping).where(
            ExternalMapping.clinic_id == value.clinic_id,
            ExternalMapping.entity_type == "DOCTOR",
            ExternalMapping.external_id == payload.external_doctor_id,
            ExternalMapping.source_system == payload.source_system,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Doctor mapping already exists")
    row = ExternalMapping(
        clinic_id=value.clinic_id,
        entity_type="DOCTOR",
        internal_id=doctor.id,
        external_id=payload.external_doctor_id,
        source_system=payload.source_system,
    )
    db.add(row)
    add_integration_log(db, request, value, started, 201)
    db.commit()
    return {
        "endoscan_doctor_id": doctor.id,
        "external_doctor_id": payload.external_doctor_id,
    }


@router.post("/patients", status_code=201)
def create_external_patient(
    payload: ExternalPatientCreate,
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("patients:write")),
    db: Session = Depends(get_db),
):
    started = time.perf_counter()
    doctor_mapping = mapping(
        db,
        clinic_id=value.clinic_id,
        entity_type="DOCTOR",
        external_id=payload.external_doctor_id,
    )
    doctor = db.get(User, doctor_mapping.internal_id)
    if not doctor or doctor.role != Role.DOCTOR:
        raise HTTPException(status_code=404, detail="Mapped doctor not found")
    patient, temporary_password = create_account(
        db,
        actor=doctor,
        role=Role.PATIENT,
        clinic_id=value.clinic_id,
        username=payload.username,
        full_name=payload.full_name,
        email=None,
        phone=payload.phone,
        external_id=payload.external_patient_id,
    )
    db.add(
        DoctorPatient(
            clinic_id=value.clinic_id,
            doctor_id=doctor.id,
            patient_id=patient.id,
            status=EntityStatus.ACTIVE,
        )
    )
    db.add(
        ExternalMapping(
            clinic_id=value.clinic_id,
            entity_type="PATIENT",
            internal_id=patient.id,
            external_id=payload.external_patient_id,
            source_system="clinic_api",
        )
    )
    add_integration_log(db, request, value, started, 201)
    db.commit()
    return {
        "endoscan_patient_id": patient.id,
        "status": "created",
        "temporary_password": temporary_password,
    }


@router.get("/patients")
def list_patients(
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("patients:read")),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
):
    started = time.perf_counter()
    rows = db.execute(
        select(User, ExternalMapping.external_id)
        .join(
            ExternalMapping,
            (ExternalMapping.clinic_id == User.clinic_id)
            & (ExternalMapping.entity_type == "PATIENT")
            & (ExternalMapping.internal_id == User.id),
        )
        .where(
            User.clinic_id == value.clinic_id,
            User.role == Role.PATIENT,
            User.deleted_at.is_(None),
        )
        .order_by(User.full_name)
        .offset(offset)
        .limit(limit)
    ).all()
    add_integration_log(db, request, value, started, 200)
    db.commit()
    return [
        {
            "endoscan_patient_id": patient.id,
            "external_patient_id": external_id,
            "full_name": patient.full_name,
            "status": patient.status,
        }
        for patient, external_id in rows
    ]


@router.post("/analyses", status_code=202)
async def create_external_analysis(
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("analyses:create")),
    db: Session = Depends(get_db),
    external_doctor_id: str = Form(..., max_length=255),
    external_patient_id: str = Form(..., max_length=255),
    external_analysis_id: str | None = Form(None, max_length=255),
    age: int | None = Form(None, ge=0, le=130),
    gender: str | None = Form(None, max_length=30),
    file: UploadFile = File(...),
):
    started = time.perf_counter()
    enforce_rate_limit(
        request,
        scope="integration-analysis",
        limit=1000,
        window_seconds=86400,
        identity=value.key_id,
    )
    doctor_row = mapping(
        db,
        clinic_id=value.clinic_id,
        entity_type="DOCTOR",
        external_id=external_doctor_id,
    )
    patient_row = mapping(
        db,
        clinic_id=value.clinic_id,
        entity_type="PATIENT",
        external_id=external_patient_id,
    )
    link = get_doctor_patient(db, doctor_row.internal_id, patient_row.internal_id)
    content, content_type, width, height, digest = await validate_image_upload(file)
    key = storage.put(value.clinic_id, content, content_type)
    image = ImageAsset(
        clinic_id=value.clinic_id,
        uploaded_by=doctor_row.internal_id,
        storage_key=key,
        content_type=content_type,
        size_bytes=len(content),
        sha256=digest,
        width=width,
        height=height,
        original_filename=file.filename,
    )
    db.add(image)
    db.flush()
    analysis = Analysis(
        clinic_id=link.clinic_id,
        doctor_id=doctor_row.internal_id,
        patient_id=patient_row.internal_id,
        image_id=image.id,
        external_id=external_analysis_id,
    )
    db.add(analysis)
    db.flush()
    add_integration_log(db, request, value, started, 202)
    db.commit()
    run_doctor_analysis.delay(analysis.id, age, gender)
    return {
        "analysis_id": analysis.id,
        "external_id": external_analysis_id,
        "status": analysis.status,
    }


@router.get("/analyses/{analysis_id}")
def analysis_status(
    analysis_id: int,
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("analyses:read")),
    db: Session = Depends(get_db),
):
    started = time.perf_counter()
    analysis = db.get(Analysis, analysis_id)
    if not analysis or analysis.clinic_id != value.clinic_id:
        raise HTTPException(status_code=404, detail="Analysis not found")
    add_integration_log(db, request, value, started, 200)
    db.commit()
    return {
        "analysis_id": analysis.id,
        "external_id": analysis.external_id,
        "status": analysis.status,
        "doctor_visible_result": analysis.ai_result,
    }


@router.put("/webhook")
def update_webhook(
    payload: WebhookSettings,
    request: Request,
    value: IntegrationPrincipal = Depends(require_scope("webhooks:write")),
    db: Session = Depends(get_db),
):
    started = time.perf_counter()
    config = db.scalar(
        select(ClinicIntegration).where(
            ClinicIntegration.clinic_id == value.clinic_id
        )
    )
    if not config:
        raise HTTPException(status_code=404, detail="Integration settings not found")
    config.webhook_url = str(payload.webhook_url)
    db.add(
        WebhookEvent(
            clinic_id=value.clinic_id,
            event_type="WEBHOOK_CONFIGURATION_UPDATED",
            payload={"webhook_url": str(payload.webhook_url)},
            status="RECORDED",
        )
    )
    add_integration_log(db, request, value, started, 200)
    db.commit()
    return {"status": "configured"}


@router.get("/logs")
def integration_logs(
    value: IntegrationPrincipal = Depends(require_scope("logs:read")),
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=100000),
):
    return db.scalars(
        select(IntegrationLog)
        .where(IntegrationLog.clinic_id == value.clinic_id)
        .order_by(IntegrationLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
