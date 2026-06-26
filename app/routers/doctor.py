from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import DoctorUser
from app.models import (
    Analysis,
    AnalysisReview,
    AnalysisStatus,
    Appointment,
    ChatMessage,
    DoctorPatient,
    EntityStatus,
    ImageAsset,
    RiskLevel,
    Role,
    TreatmentPlan,
    User,
)
from app.schemas import (
    AccountCreated,
    AnalysisOut,
    AnalysisReviewRequest,
    AppointmentCreate,
    AppointmentOut,
    ChatMessageCreate,
    ChatMessageOut,
    PasswordReset,
    PatientCreate,
    TreatmentPlanCreate,
    TreatmentPlanOut,
    UserOut,
)
from app.security import decrypt_text, encrypt_text
from app.security_controls import doctor_daily_analysis_limit, enforce_rate_limit
from app.services import (
    audit,
    create_account,
    feature_enabled,
    get_doctor_patient,
    get_or_create_conversation,
    reset_password,
)
from app.storage import storage, validate_image_upload
from app.tasks import run_doctor_analysis


router = APIRouter(prefix="/doctor", tags=["doctor"])


@router.get("/dashboard")
def dashboard(user: DoctorUser, db: Session = Depends(get_db)):
    return {
        "patients": db.scalar(
            select(func.count(DoctorPatient.id)).where(
                DoctorPatient.doctor_id == user.id,
                DoctorPatient.status == EntityStatus.ACTIVE,
            )
        )
        or 0,
        "pending_analyses": db.scalar(
            select(func.count(Analysis.id)).where(
                Analysis.doctor_id == user.id,
                Analysis.status.in_(
                    [AnalysisStatus.PENDING, AnalysisStatus.PROCESSING]
                ),
            )
        )
        or 0,
        "high_risk": db.scalar(
            select(func.count(Analysis.id)).where(
                Analysis.doctor_id == user.id, Analysis.risk_level == RiskLevel.HIGH
            )
        )
        or 0,
    }


@router.post("/patients", response_model=AccountCreated, status_code=201)
def create_patient(
    payload: PatientCreate, user: DoctorUser, db: Session = Depends(get_db)
):
    if not user.clinic_id:
        raise HTTPException(
            status_code=409, detail="Doctor is not assigned to a clinic"
        )
    account_fields = payload.model_dump(
        exclude={"diagnosis_group", "treatment_started_at"}
    )
    patient, password = create_account(
        db,
        actor=user,
        role=Role.PATIENT,
        clinic_id=user.clinic_id,
        **account_fields,
    )
    db.add(
        DoctorPatient(
            clinic_id=user.clinic_id,
            doctor_id=user.id,
            patient_id=patient.id,
            diagnosis_group=payload.diagnosis_group,
            treatment_started_at=payload.treatment_started_at,
        )
    )
    db.commit()
    return AccountCreated(
        id=patient.id,
        username=patient.username,
        role=patient.role,
        temporary_password=password,
        password_expires_at=patient.temporary_password_expires_at,
    )


@router.get("/patients", response_model=list[UserOut])
def list_patients(
    user: DoctorUser,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
    search: str | None = Query(None, max_length=100),
    sort: str = Query("name", pattern=r"^(name|created_at)$"),
    direction: str = Query("asc", pattern=r"^(asc|desc)$"),
):
    statement = (
        select(User)
        .join(DoctorPatient, DoctorPatient.patient_id == User.id)
        .where(
            DoctorPatient.doctor_id == user.id,
            DoctorPatient.status == EntityStatus.ACTIVE,
            User.deleted_at.is_(None),
        )
    )
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(User.full_name.ilike(term), User.username.ilike(term))
        )
    sort_column = User.full_name if sort == "name" else User.created_at
    ordering = desc(sort_column) if direction == "desc" else asc(sort_column)
    return db.scalars(statement.order_by(ordering).offset(offset).limit(limit)).all()


@router.get("/patients/{patient_id}", response_model=UserOut)
def patient_detail(patient_id: int, user: DoctorUser, db: Session = Depends(get_db)):
    get_doctor_patient(db, user.id, patient_id)
    patient = db.get(User, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.post("/patients/{patient_id}/reset-password", response_model=AccountCreated)
def reset_patient_password(
    patient_id: int,
    payload: PasswordReset,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    get_doctor_patient(db, user.id, patient_id)
    patient = db.get(User, patient_id)
    password = reset_password(db, user, patient, payload.temporary_password)
    db.commit()
    return AccountCreated(
        id=patient.id,
        username=patient.username,
        role=patient.role,
        temporary_password=password,
        password_expires_at=patient.temporary_password_expires_at,
    )


@router.post("/analyses", response_model=AnalysisOut, status_code=202)
async def create_analysis(
    request: Request,
    user: DoctorUser,
    db: Session = Depends(get_db),
    patient_id: int = Form(...),
    age: int | None = Form(None, ge=0, le=130),
    gender: str | None = Form(None, max_length=30),
    external_id: str | None = Form(None, max_length=255),
    file: UploadFile = File(...),
):
    enforce_rate_limit(
        request,
        scope="doctor-analysis-minute",
        limit=10,
        window_seconds=60,
        identity=user.id,
    )
    enforce_rate_limit(
        request,
        scope="doctor-analysis-day",
        limit=doctor_daily_analysis_limit(),
        window_seconds=86400,
        identity=user.id,
    )
    link = get_doctor_patient(db, user.id, patient_id)
    if not feature_enabled(db, link.clinic_id, "doctor_ai_analysis", default=True):
        raise HTTPException(
            status_code=403, detail="AI analysis is disabled for this clinic"
        )
    content, content_type, width, height, digest = await validate_image_upload(file)
    key = storage.put(link.clinic_id, content, content_type)
    image = ImageAsset(
        clinic_id=link.clinic_id,
        uploaded_by=user.id,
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
        doctor_id=user.id,
        patient_id=patient_id,
        image_id=image.id,
        external_id=external_id,
    )
    db.add(analysis)
    db.flush()
    audit(
        db,
        actor=user,
        action="DOCTOR_QUEUED_AI_ANALYSIS",
        target_type="analysis",
        target_id=analysis.id,
    )
    db.commit()
    run_doctor_analysis.delay(analysis.id, age, gender)
    db.refresh(analysis)
    return analysis


@router.get("/analyses", response_model=list[AnalysisOut])
def list_analyses(
    user: DoctorUser,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
    sort: str = Query("created_at", pattern=r"^(created_at|status|risk)$"),
    direction: str = Query("desc", pattern=r"^(asc|desc)$"),
):
    sort_columns = {
        "created_at": Analysis.created_at,
        "status": Analysis.status,
        "risk": Analysis.risk_level,
    }
    sort_column = sort_columns[sort]
    ordering = desc(sort_column) if direction == "desc" else asc(sort_column)
    return db.scalars(
        select(Analysis)
        .where(Analysis.doctor_id == user.id)
        .order_by(ordering)
        .offset(offset)
        .limit(limit)
    ).all()


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: int, user: DoctorUser, db: Session = Depends(get_db)):
    analysis = db.get(Analysis, analysis_id)
    if not analysis or analysis.doctor_id != user.id:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return analysis


@router.get("/analyses/{analysis_id}/status")
def get_analysis_status(
    analysis_id: int, user: DoctorUser, db: Session = Depends(get_db)
):
    analysis = db.get(Analysis, analysis_id)
    if not analysis or analysis.doctor_id != user.id:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return {"analysis_id": analysis.id, "status": analysis.status}


@router.post("/analyses/{analysis_id}/review", response_model=AnalysisOut)
def review_analysis(
    analysis_id: int,
    payload: AnalysisReviewRequest,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    analysis = db.get(Analysis, analysis_id)
    if not analysis or analysis.doctor_id != user.id:
        raise HTTPException(status_code=404, detail="Analysis not found")
    analysis.doctor_final_note = payload.doctor_final_note
    analysis.doctor_final_status = "FINAL"
    analysis.status = AnalysisStatus.REVIEWED
    analysis.reviewed_at = datetime.now(timezone.utc)
    db.add(
        AnalysisReview(
            analysis_id=analysis.id,
            reviewed_by=user.id,
            useful=payload.useful,
            correction=payload.correction,
            final_risk_level=payload.final_risk_level,
        )
    )
    audit(
        db,
        actor=user,
        action="DOCTOR_REVIEWED_ANALYSIS",
        target_type="analysis",
        target_id=analysis.id,
    )
    db.commit()
    return analysis


@router.get("/chats")
def list_chats(user: DoctorUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(User)
        .join(DoctorPatient, DoctorPatient.patient_id == User.id)
        .where(
            DoctorPatient.doctor_id == user.id,
            DoctorPatient.status == EntityStatus.ACTIVE,
            User.deleted_at.is_(None),
        )
        .order_by(User.full_name)
    ).all()
    return [
        {"patient_id": row.id, "patient_name": row.full_name, "username": row.username}
        for row in rows
    ]


@router.get("/chats/{patient_id}", response_model=list[ChatMessageOut])
def chat_messages(
    patient_id: int,
    user: DoctorUser,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100000),
):
    link = get_doctor_patient(db, user.id, patient_id)
    conversation = get_or_create_conversation(db, link)
    rows = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conversation.id,
            ChatMessage.deleted_at.is_(None),
        )
        .order_by(ChatMessage.created_at)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        ChatMessageOut(
            id=row.id,
            sender_id=row.sender_id,
            message=decrypt_text(row.encrypted_message),
            urgency=row.urgency,
            read_at=row.read_at,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post(
    "/chats/{patient_id}/messages", response_model=ChatMessageOut, status_code=201
)
def send_message(
    patient_id: int,
    payload: ChatMessageCreate,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    link = get_doctor_patient(db, user.id, patient_id)
    conversation = get_or_create_conversation(db, link)
    message = ChatMessage(
        conversation_id=conversation.id,
        sender_id=user.id,
        encrypted_message=encrypt_text(payload.message),
    )
    db.add(message)
    audit(
        db,
        actor=user,
        action="DOCTOR_SENT_MESSAGE",
        target_type="patient",
        target_id=patient_id,
    )
    db.commit()
    db.refresh(message)
    return ChatMessageOut(
        id=message.id,
        sender_id=message.sender_id,
        message=payload.message,
        urgency=message.urgency,
        read_at=None,
        created_at=message.created_at,
    )


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
def create_appointment(
    payload: AppointmentCreate, user: DoctorUser, db: Session = Depends(get_db)
):
    link = get_doctor_patient(db, user.id, payload.patient_id)
    item = Appointment(
        clinic_id=link.clinic_id, doctor_id=user.id, **payload.model_dump()
    )
    db.add(item)
    audit(
        db,
        actor=user,
        action="DOCTOR_CREATED_APPOINTMENT",
        target_type="patient",
        target_id=payload.patient_id,
    )
    db.commit()
    db.refresh(item)
    return item


@router.post("/treatment-plans", response_model=TreatmentPlanOut, status_code=201)
def create_treatment_plan(
    payload: TreatmentPlanCreate, user: DoctorUser, db: Session = Depends(get_db)
):
    link = get_doctor_patient(db, user.id, payload.patient_id)
    item = TreatmentPlan(
        clinic_id=link.clinic_id, doctor_id=user.id, **payload.model_dump()
    )
    db.add(item)
    audit(
        db,
        actor=user,
        action="DOCTOR_CREATED_TREATMENT_PLAN",
        target_type="patient",
        target_id=payload.patient_id,
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/statistics")
def statistics(user: DoctorUser, db: Session = Depends(get_db)):
    total = (
        db.scalar(
            select(func.count(DoctorPatient.id)).where(
                DoctorPatient.doctor_id == user.id
            )
        )
        or 0
    )
    analyses = (
        db.scalar(select(func.count(Analysis.id)).where(Analysis.doctor_id == user.id))
        or 0
    )
    high_risk = (
        db.scalar(
            select(func.count(Analysis.id)).where(
                Analysis.doctor_id == user.id, Analysis.risk_level == RiskLevel.HIGH
            )
        )
        or 0
    )
    unread = (
        db.scalar(
            select(func.count(ChatMessage.id))
            .join(
                DoctorPatient,
                DoctorPatient.patient_id == ChatMessage.sender_id,
            )
            .where(DoctorPatient.doctor_id == user.id, ChatMessage.read_at.is_(None))
        )
        or 0
    )
    return {
        "patients": total,
        "analyses": analyses,
        "high_risk": high_risk,
        "unread_messages": unread,
    }

