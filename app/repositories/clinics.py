from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Clinic


class ClinicRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_id(self, clinic_id: int) -> Clinic | None:
        return self.db.get(Clinic, clinic_id)

    def active_list(self) -> list[Clinic]:
        return list(
            self.db.scalars(
                select(Clinic).where(Clinic.deleted_at.is_(None)).order_by(Clinic.name)
            ).all()
        )

    def add(self, clinic: Clinic) -> Clinic:
        self.db.add(clinic)
        self.db.flush()
        return clinic
