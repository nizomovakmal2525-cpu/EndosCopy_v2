from __future__ import annotations

import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.ai import patient_advice
from app.config import get_settings
from app.db import get_db
from app.dependencies import PatientUser
from app.domain_services.knowledge import KnowledgeService
from app.models import (
    AIRequest,
    Appointment,
    ChatMessage,
    DoctorPatient,
    NewsArticle,
    PatientAIChat,
    Role,
    SupportTicket,
    TreatmentPlan,
    User,
)
from app.models_quality import AISafetyEvent
from app.providers import get_ai_provider
from app.schemas import (
    AppointmentOut,
    ChatMessageCreate,
    ChatMessageOut,
    NewsOut,
    PatientAdviceRequest,
    PatientAdviceResponse,
    TicketCreate,
    TicketOut,
    TreatmentPlanOut,
    UserOut,
)
from app.security import decrypt_text, encrypt_text
from app.services import (
    audit,
    detect_emergency,
    feature_enabled,
    get_or_create_conversation,
    notify_doctor_emergency,
)


router = APIRouter(prefix="/patient", tags=["patient"])
settings = get_settings()


def _link(db: Session, patient_id: int) -> DoctorPatient:
    link = db.scalar(
        select(DoctorPatient).where(
            DoctorPatient.patient_id == patient_id,
            DoctorPatient.status == "ACTIVE",
        )
    )
    if not link:
        raise HTTPException(status_code=404, detail="No active doctor assignment")
    return link


@router.get("/dashboard")
def dashboard(user: PatientUser, db: Session = Depends(get_db)):
    link = _link(db, user.id)
    doctor = db.get(User, link.doctor_id)
    next_appointment = db.scalar(
        select(Appointment)
        .where(
            Appointment.patient_id == user.id,
            Appointment.scheduled_at >= datetime.now(timezone.utc),
            Appointment.status == "PLANNED",
        )
        .order_by(Appointment.scheduled_at)
    )
    return {
        "doctor": {"id": doctor.id, "full_name": doctor.full_name} if doctor else None,
        "treatment_started_at": link.treatment_started_at,
        "next_appointment": next_appointment,
        "status": "DOCTOR_MONITORED",
    }


@router.get("/my-doctor", response_model=UserOut)
def my_doctor(user: PatientUser, db: Session = Depends(get_db)):
    return db.get(User, _link(db, user.id).doctor_id)


@router.get("/chat", response_model=list[ChatMessageOut])
def chat(user: PatientUser, db: Session = Depends(get_db)):
    link = _link(db, user.id)
    conversation = get_or_create_conversation(db, link)
    rows = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conversation.id,
            ChatMessage.deleted_at.is_(None),
        )
        .order_by(ChatMessage.created_at)
    ).all()
    for row in rows:
        if row.sender_id != user.id and not row.read_at:
            row.read_at = datetime.now(timezone.utc)
    db.commit()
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


@router.post("/chat/messages", response_model=ChatMessageOut, status_code=201)
def send_message(
    payload: ChatMessageCreate,
    user: PatientUser,
    db: Session = Depends(get_db),
):
    link = _link(db, user.id)
    conversation = get_or_create_conversation(db, link)
    from app.models import RiskLevel

    emergency = detect_emergency(payload.message)
    message = ChatMessage(
        conversation_id=conversation.id,
        sender_id=user.id,
        encrypted_message=encrypt_text(payload.message),
        urgency=RiskLevel.HIGH if emergency else RiskLevel.LOW,
    )
    db.add(message)
    if emergency:
        notify_doctor_emergency(db, link, payload.message)
    audit(
        db,
        actor=user,
        action="PATIENT_SENT_MESSAGE",
        target_type="doctor",
        target_id=link.doctor_id,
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


@router.post("/ai-advice", response_model=PatientAdviceResponse)
def ai_advice(
    payload: PatientAdviceRequest,
    user: PatientUser,
    db: Session = Depends(get_db),
):
    link = _link(db, user.id)
    if not feature_enabled(db, link.clinic_id, "patient_ai_chat", default=True):
        raise HTTPException(status_code=403, detail="Patient AI advice is disabled")
    started = time.perf_counter()
    context = KnowledgeService(db).context_for_patient(link.clinic_id)
    result, safety_flag = patient_advice(payload.question, knowledge_context=context)
    provider = get_ai_provider()
    request_log = AIRequest(
        clinic_id=link.clinic_id,
        requested_by=user.id,
        patient_id=user.id,
        ai_type="PATIENT_ADVICE_CHAT",
        provider=provider.name if provider else "SAFE_FALLBACK",
        model_name=provider.model if provider else settings.active_ai_model,
        status="BLOCKED_BY_SAFETY" if safety_flag else "SUCCESS",
        prompt_version="patient-kb-v1",
        response_received_at=datetime.now(timezone.utc),
        latency_ms=int((time.perf_counter() - started) * 1000),
        safety_flag=safety_flag,
    )
    db.add(request_log)
    db.flush()
    db.add(
        PatientAIChat(
            clinic_id=link.clinic_id,
            patient_id=user.id,
            doctor_id=link.doctor_id,
            encrypted_question=encrypt_text(payload.question),
            encrypted_answer=encrypt_text(result.answer),
            urgency=result.urgency,
            safety_disclaimer=result.doctor_disclaimer,
            safety_blocked=safety_flag,
        )
    )
    if safety_flag:
        db.add(
            AISafetyEvent(
                ai_request_id=request_log.id,
                clinic_id=link.clinic_id,
                severity="HIGH" if result.urgency.value == "HIGH" else "MEDIUM",
                issue_type="PATIENT_RESPONSE_SAFETY_BLOCK",
                description="Emergency trigger or unsafe generated response was blocked",
            )
        )
    if result.urgency.value == "HIGH":
        notify_doctor_emergency(db, link, payload.question)
    audit(
        db,
        actor=user,
        action="PATIENT_USED_AI_ADVICE",
        target_type="patient",
        target_id=user.id,
        details={"knowledge_sources_used": bool(context), "safety_flag": safety_flag},
    )
    db.commit()
    return PatientAdviceResponse(
        **result.model_dump(),
        doctor_notified=result.urgency.value == "HIGH",
    )


@router.get("/news", response_model=list[NewsOut])
def news(user: PatientUser, db: Session = Depends(get_db)):
    return db.scalars(
        select(NewsArticle)
        .where(
            NewsArticle.status == "PUBLISHED",
            or_(
                NewsArticle.clinic_id.is_(None), NewsArticle.clinic_id == user.clinic_id
            ),
            NewsArticle.target_role.in_(["ALL", Role.PATIENT.value]),
        )
        .order_by(NewsArticle.published_at.desc())
    ).all()


@router.post("/support", response_model=TicketOut, status_code=201)
def create_ticket(
    payload: TicketCreate,
    user: PatientUser,
    db: Session = Depends(get_db),
):
    ticket = SupportTicket(
        clinic_id=user.clinic_id,
        user_id=user.id,
        type=payload.type,
        title=payload.title,
        encrypted_message=encrypt_text(payload.message),
    )
    db.add(ticket)
    audit(db, actor=user, action="PATIENT_CREATED_SUPPORT_TICKET", target_type="ticket")
    db.commit()
    db.refresh(ticket)
    return TicketOut(
        id=ticket.id,
        user_id=ticket.user_id,
        type=ticket.type,
        title=ticket.title,
        message=payload.message,
        reply="",
        status=ticket.status,
        created_at=ticket.created_at,
    )


@router.get("/support", response_model=list[TicketOut])
def tickets(user: PatientUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(SupportTicket)
        .where(SupportTicket.user_id == user.id)
        .order_by(SupportTicket.created_at.desc())
    ).all()
    return [
        TicketOut(
            id=row.id,
            user_id=row.user_id,
            type=row.type,
            title=row.title,
            message=decrypt_text(row.encrypted_message),
            reply=decrypt_text(row.encrypted_reply),
            status=row.status,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/support/{ticket_id}", response_model=TicketOut)
def ticket_detail(ticket_id: int, user: PatientUser, db: Session = Depends(get_db)):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket or ticket.user_id != user.id:
        raise HTTPException(status_code=404, detail="Support ticket not found")
    return TicketOut(
        id=ticket.id,
        user_id=ticket.user_id,
        type=ticket.type,
        title=ticket.title,
        message=decrypt_text(ticket.encrypted_message),
        reply=decrypt_text(ticket.encrypted_reply),
        status=ticket.status,
        created_at=ticket.created_at,
    )


@router.get("/timeline")
def timeline(user: PatientUser, db: Session = Depends(get_db)):
    appointments = db.scalars(
        select(Appointment)
        .where(Appointment.patient_id == user.id)
        .order_by(Appointment.scheduled_at.desc())
    ).all()
    plans = db.scalars(
        select(TreatmentPlan)
        .where(TreatmentPlan.patient_id == user.id)
        .order_by(TreatmentPlan.created_at.desc())
    ).all()
    return {
        "appointments": [AppointmentOut.model_validate(item) for item in appointments],
        "treatment_plans": [TreatmentPlanOut.model_validate(item) for item in plans],
    }

