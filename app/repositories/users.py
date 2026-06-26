from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role, User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def by_username(self, username: str) -> User | None:
        return self.db.scalar(
            select(User).where(User.username == username.lower().strip())
        )

    def by_role(self, clinic_id: int, role: Role) -> list[User]:
        return list(
            self.db.scalars(
                select(User).where(
                    User.clinic_id == clinic_id,
                    User.role == role,
                    User.deleted_at.is_(None),
                )
            ).all()
        )

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user
