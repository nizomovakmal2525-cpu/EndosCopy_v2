from __future__ import annotations

from sqlalchemy.orm import Session

from app.repositories.quality import QualityRepository


class KnowledgeService:
    def __init__(self, db: Session):
        self.repository = QualityRepository(db)

    def context_for_patient(self, clinic_id: int | None, limit: int = 8) -> str:
        documents = self.repository.approved_knowledge(clinic_id)[:limit]
        if not documents:
            return ""
        return "\n\n".join(
            f"[{item.source_name} | {item.title} | v{item.version}]\n{item.content}"
            for item in documents
        )
