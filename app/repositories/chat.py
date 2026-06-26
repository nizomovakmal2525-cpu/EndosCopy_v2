from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChatConversation, ChatMessage


class ChatRepository:
    def __init__(self, db: Session):
        self.db = db

    def conversation(self, doctor_id: int, patient_id: int) -> ChatConversation | None:
        return self.db.scalar(
            select(ChatConversation).where(
                ChatConversation.doctor_id == doctor_id,
                ChatConversation.patient_id == patient_id,
            )
        )

    def messages(self, conversation_id: int) -> list[ChatMessage]:
        return list(
            self.db.scalars(
                select(ChatMessage)
                .where(
                    ChatMessage.conversation_id == conversation_id,
                    ChatMessage.deleted_at.is_(None),
                )
                .order_by(ChatMessage.created_at)
            ).all()
        )
