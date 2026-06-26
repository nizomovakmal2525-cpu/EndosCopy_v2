from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete


TEST_DB = Path(__file__).resolve().parents[1] / "test_endoscan.db"
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = "test_private_uploads"
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["SECRET_KEY"] = (
    "test-secret-key-with-more-than-sixty-four-characters-for-isolation"
)
os.environ["AI_PROVIDER"] = "gemini"
os.environ["GEMINI_API_KEY"] = ""

from app import events, models, models_quality  # noqa: E402,F401
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Clinic, DoctorPatient, EntityStatus, Role, SessionToken, User  # noqa: E402
from app.security import create_token, hash_password, hash_token  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def schema():
    if TEST_DB.exists():
        TEST_DB.unlink()
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture(autouse=True)
def clean_database(schema):
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(delete(table))
        db.commit()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_user(
    db,
    *,
    username: str,
    role: Role,
    clinic_id: int | None = None,
    mfa_enabled: bool = False,
) -> User:
    user = User(
        username=username,
        full_name=username.title(),
        password_hash=hash_password("StrongPassword123!"),
        role=role,
        clinic_id=clinic_id,
        status=EntityStatus.ACTIVE,
        force_password_change=False,
        mfa_enabled=mfa_enabled,
    )
    db.add(user)
    db.flush()
    return user


def access_header(db, user: User) -> dict[str, str]:
    token, expires_at = create_token(
        user.id, user.role.value, "access", timedelta(minutes=30)
    )
    db.add(
        SessionToken(
            user_id=user.id,
            token_hash=hash_token(token),
            token_type="access",
            expires_at=expires_at,
        )
    )
    db.commit()
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def tenant_graph():
    with SessionLocal() as db:
        clinic_a = Clinic(name="Clinic A")
        clinic_b = Clinic(name="Clinic B")
        db.add_all([clinic_a, clinic_b])
        db.flush()
        ceo = create_user(db, username="ceo", role=Role.CEO, mfa_enabled=True)
        admin_a = create_user(
            db,
            username="admin_a",
            role=Role.CLINIC_ADMIN,
            clinic_id=clinic_a.id,
            mfa_enabled=True,
        )
        doctor_a = create_user(
            db, username="doctor_a", role=Role.DOCTOR, clinic_id=clinic_a.id
        )
        doctor_b = create_user(
            db, username="doctor_b", role=Role.DOCTOR, clinic_id=clinic_b.id
        )
        patient_a = create_user(
            db, username="patient_a", role=Role.PATIENT, clinic_id=clinic_a.id
        )
        patient_b = create_user(
            db, username="patient_b", role=Role.PATIENT, clinic_id=clinic_b.id
        )
        db.add_all(
            [
                DoctorPatient(
                    clinic_id=clinic_a.id,
                    doctor_id=doctor_a.id,
                    patient_id=patient_a.id,
                ),
                DoctorPatient(
                    clinic_id=clinic_b.id,
                    doctor_id=doctor_b.id,
                    patient_id=patient_b.id,
                ),
            ]
        )
        db.commit()
        result = {
            "clinic_a": clinic_a.id,
            "clinic_b": clinic_b.id,
            "ceo": ceo.id,
            "admin_a": admin_a.id,
            "doctor_a": doctor_a.id,
            "doctor_b": doctor_b.id,
            "patient_a": patient_a.id,
            "patient_b": patient_b.id,
        }
    return result


@pytest.fixture
def auth_for():
    def factory(user_id: int):
        with SessionLocal() as db:
            user = db.get(User, user_id)
            return access_header(db, user)

    return factory
