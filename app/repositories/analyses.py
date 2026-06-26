from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Analysis


class AnalysisRepository:
    def __init__(self, db: Session):
        self.db = db

    def for_doctor(self, doctor_id: int) -> list[Analysis]:
        return list(
            self.db.scalars(
                select(Analysis)
                .where(Analysis.doctor_id == doctor_id)
                .order_by(Analysis.created_at.desc())
            ).all()
        )

    def owned(self, analysis_id: int, doctor_id: int) -> Analysis | None:
        return self.db.scalar(
            select(Analysis).where(
                Analysis.id == analysis_id,
                Analysis.doctor_id == doctor_id,
            )
        )

    def add(self, analysis: Analysis) -> Analysis:
        self.db.add(analysis)
        self.db.flush()
        return analysis
