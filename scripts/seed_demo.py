from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import models, models_documents, models_quality  # noqa: E402,F401
from app.config import get_settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import EntityStatus, Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402


settings = get_settings()
if settings.app_env == "production":
    raise SystemExit("Demo seed is forbidden in production")

Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    existing = db.scalar(select(User).where(User.username == "demo_ceo"))
    if not existing:
        db.add(
            User(
                username="demo_ceo",
                full_name="Demo CEO",
                password_hash=hash_password("DemoPassword123!"),
                role=Role.CEO,
                status=EntityStatus.ACTIVE,
                force_password_change=False,
                mfa_enabled=False,
            )
        )
        db.commit()
        print("Demo CEO created")
    else:
        print("Demo CEO already exists")
