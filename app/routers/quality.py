from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.dependencies import CEOUser, DoctorUser
from app.models import Analysis, ImageAsset, Role, User
from app.models_quality import GoldDatasetCase, MedicalKnowledgeBase
from app.quality_service import calculate_quality_metrics, create_evaluation
from app.report_service import generate_doctor_report
from app.repositories.quality import QualityRepository
from app.schemas import AccountCreate, AccountCreated
from app.schemas_quality import EvaluationCreate, GoldCaseCreate, KnowledgeCreate
from app.services import audit, create_account


settings = get_settings()
doctor_router = APIRouter(prefix="/doctor", tags=["ai-quality"])
ceo_router = APIRouter(prefix=settings.ceo_api_prefix, tags=["ai-quality"])


@doctor_router.post("/analyses/{analysis_id}/evaluation", status_code=201)
def evaluate_analysis(
    analysis_id: int,
    payload: EvaluationCreate,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    return create_evaluation(
        db,
        doctor=user,
        analysis_id=analysis_id,
        **payload.model_dump(),
    )


@doctor_router.get("/analyses/{analysis_id}/report")
def download_report(
    analysis_id: int,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    analysis = db.get(Analysis, analysis_id)
    if not analysis or analysis.doctor_id != user.id:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if analysis.doctor_final_status != "FINAL":
        raise HTTPException(status_code=409, detail="Doctor final review is required")
    patient = db.get(User, analysis.patient_id)
    row, content = generate_doctor_report(
        db,
        analysis=analysis,
        doctor=user,
        patient=patient,
    )
    audit(
        db,
        actor=user,
        action="DOCTOR_GENERATED_REPORT",
        target_type="document",
        target_id=row.id,
    )
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="endoscan-analysis-{analysis.id}.pdf"'
        },
    )


@doctor_router.get("/knowledge")
def doctor_knowledge(user: DoctorUser, db: Session = Depends(get_db)):
    return db.scalars(
        select(MedicalKnowledgeBase)
        .where(
            or_(
                MedicalKnowledgeBase.clinic_id.is_(None),
                MedicalKnowledgeBase.clinic_id == user.clinic_id,
            )
        )
        .order_by(MedicalKnowledgeBase.created_at.desc())
    ).all()


@doctor_router.post("/knowledge/{knowledge_id}/approve", status_code=204)
def approve_knowledge(
    knowledge_id: int,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    item = db.get(MedicalKnowledgeBase, knowledge_id)
    if not item or (item.clinic_id is not None and item.clinic_id != user.clinic_id):
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    item.approved_by = user.id
    item.approved_at = datetime.now(timezone.utc)
    item.active = True
    audit(
        db,
        actor=user,
        action="DOCTOR_APPROVED_MEDICAL_KNOWLEDGE",
        target_type="knowledge",
        target_id=item.id,
    )
    db.commit()


@doctor_router.post("/knowledge-base/{item_id}/approve", status_code=204)
def approve_knowledge_base_alias(
    item_id: int,
    user: DoctorUser,
    db: Session = Depends(get_db),
):
    return approve_knowledge(item_id, user, db)


@ceo_router.get("/ai-quality")
def ai_quality(
    user: CEOUser,
    clinic_id: int | None = None,
    db: Session = Depends(get_db),
):
    repo = QualityRepository(db)
    return {
        "metrics": calculate_quality_metrics(repo.evaluations(clinic_id)),
        "safety_events": repo.safety_events(clinic_id)[:100],
    }


@ceo_router.post("/knowledge", status_code=201)
@ceo_router.post("/knowledge-base", status_code=201)
def create_knowledge(
    payload: KnowledgeCreate,
    user: CEOUser,
    db: Session = Depends(get_db),
):
    item = MedicalKnowledgeBase(**payload.model_dump(), active=False)
    db.add(item)
    audit(
        db,
        actor=user,
        action="CEO_CREATED_MEDICAL_KNOWLEDGE",
        target_type="knowledge",
    )
    db.commit()
    db.refresh(item)
    return item


@ceo_router.get("/knowledge")
@ceo_router.get("/knowledge-base")
def list_knowledge(user: CEOUser, db: Session = Depends(get_db)):
    return db.scalars(
        select(MedicalKnowledgeBase).order_by(MedicalKnowledgeBase.created_at.desc())
    ).all()


@ceo_router.post("/gold-dataset", status_code=201)
def create_gold_case(
    payload: GoldCaseCreate,
    user: CEOUser,
    db: Session = Depends(get_db),
):
    image = db.get(ImageAsset, payload.image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    item = GoldDatasetCase(
        **payload.model_dump(),
        approved_by=user.id,
        test_only=True,
    )
    db.add(item)
    audit(db, actor=user, action="CEO_CREATED_GOLD_CASE", target_type="gold_case")
    db.commit()
    db.refresh(item)
    return item


@ceo_router.post("/support-users", response_model=AccountCreated, status_code=201)
def create_support_user(
    payload: AccountCreate,
    user: CEOUser,
    db: Session = Depends(get_db),
):
    account, password = create_account(
        db,
        actor=user,
        role=Role.SUPPORT,
        clinic_id=None,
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

