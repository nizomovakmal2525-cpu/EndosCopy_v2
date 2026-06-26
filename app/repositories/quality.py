from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import AIRequest, Analysis
from app.models_quality import AIEvaluation, AISafetyEvent, MedicalKnowledgeBase


class QualityRepository:
    def __init__(self, db: Session):
        self.db = db

    def analysis_for_doctor(self, analysis_id: int, doctor_id: int) -> Analysis | None:
        return self.db.scalar(
            select(Analysis).where(
                Analysis.id == analysis_id, Analysis.doctor_id == doctor_id
            )
        )

    def request_for_analysis(self, analysis_id: int) -> AIRequest | None:
        return self.db.scalar(
            select(AIRequest)
            .where(AIRequest.analysis_id == analysis_id)
            .order_by(AIRequest.created_at.desc())
            .limit(1)
        )

    def evaluation_for_analysis(self, analysis_id: int) -> AIEvaluation | None:
        return self.db.scalar(
            select(AIEvaluation).where(AIEvaluation.analysis_id == analysis_id)
        )

    def evaluations(self, clinic_id: int | None = None) -> list[AIEvaluation]:
        query = select(AIEvaluation)
        if clinic_id is not None:
            query = query.where(AIEvaluation.clinic_id == clinic_id)
        return list(
            self.db.scalars(query.order_by(AIEvaluation.created_at.desc())).all()
        )

    def safety_events(self, clinic_id: int | None = None) -> list[AISafetyEvent]:
        query = select(AISafetyEvent)
        if clinic_id is not None:
            query = query.where(AISafetyEvent.clinic_id == clinic_id)
        return list(
            self.db.scalars(query.order_by(AISafetyEvent.created_at.desc())).all()
        )

    def approved_knowledge(self, clinic_id: int | None) -> list[MedicalKnowledgeBase]:
        return list(
            self.db.scalars(
                select(MedicalKnowledgeBase)
                .where(
                    MedicalKnowledgeBase.active.is_(True),
                    MedicalKnowledgeBase.approved_at.is_not(None),
                    or_(
                        MedicalKnowledgeBase.clinic_id.is_(None),
                        MedicalKnowledgeBase.clinic_id == clinic_id,
                    ),
                )
                .order_by(MedicalKnowledgeBase.updated_at.desc())
            ).all()
        )
