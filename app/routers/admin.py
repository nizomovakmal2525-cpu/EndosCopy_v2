from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import AdminUser, ReauthenticatedUser
from app.models import AuditLog, DoctorPatient, EntityStatus, Role, SupportTicket, User
from app.schemas import (
    AccountCreated,
    DoctorCreate,
    PasswordReset,
    StatusUpdate,
    UserOut,
)
from app.services import aggregate_counts, audit, create_account, reset_password


router = APIRouter(prefix="/admin", tags=["clinic-admin"])


@router.get("/dashboard")
def dashboard(user: AdminUser, db: Session = Depends(get_db)):
    return {
        "users": aggregate_counts(db, user.clinic_id),
        "active_patients": db.scalar(
            select(func.count(DoctorPatient.id)).where(
                DoctorPatient.clinic_id == user.clinic_id,
                DoctorPatient.status == EntityStatus.ACTIVE,
            )
        )
        or 0,
        "open_tickets": db.scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.clinic_id == user.clinic_id,
                SupportTicket.status.in_(["OPEN", "IN_PROGRESS"]),
            )
        )
        or 0,
    }


@router.post("/doctors", response_model=AccountCreated, status_code=201)
def create_doctor(
    payload: DoctorCreate, user: AdminUser, db: Session = Depends(get_db)
):
    if not user.clinic_id:
        raise HTTPException(status_code=409, detail="Admin is not assigned to a clinic")
    account_fields = payload.model_dump(
        exclude={"speciality", "license_number", "experience_years"}
    )
    doctor, password = create_account(
        db,
        actor=user,
        role=Role.DOCTOR,
        clinic_id=user.clinic_id,
        **account_fields,
    )
    from app.models import DoctorProfile

    db.add(
        DoctorProfile(
            user_id=doctor.id,
            speciality=payload.speciality,
            license_number=payload.license_number,
            experience_years=payload.experience_years,
        )
    )
    db.commit()
    return AccountCreated(
        id=doctor.id,
        username=doctor.username,
        role=doctor.role,
        temporary_password=password,
        password_expires_at=doctor.temporary_password_expires_at,
    )


@router.get("/doctors", response_model=list[UserOut])
def list_doctors(
    user: AdminUser,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
    search: str | None = Query(None, max_length=100),
    sort: str = Query("name", pattern=r"^(name|created_at|status)$"),
    direction: str = Query("asc", pattern=r"^(asc|desc)$"),
):
    statement = select(User).where(
        User.clinic_id == user.clinic_id,
        User.role == Role.DOCTOR,
        User.deleted_at.is_(None),
    )
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(User.full_name.ilike(term), User.username.ilike(term))
        )
    sort_columns = {
        "name": User.full_name,
        "created_at": User.created_at,
        "status": User.status,
    }
    sort_column = sort_columns[sort]
    ordering = desc(sort_column) if direction == "desc" else asc(sort_column)
    return db.scalars(statement.order_by(ordering).offset(offset).limit(limit)).all()


@router.patch("/doctors/{doctor_id}", response_model=UserOut)
def update_doctor(
    doctor_id: int,
    payload: StatusUpdate,
    user: AdminUser,
    db: Session = Depends(get_db),
):
    doctor = db.get(User, doctor_id)
    if not doctor or doctor.role != Role.DOCTOR or doctor.clinic_id != user.clinic_id:
        raise HTTPException(status_code=404, detail="Doctor not found")
    doctor.status = payload.status
    audit(
        db,
        actor=user,
        action="ADMIN_UPDATED_DOCTOR",
        target_type="user",
        target_id=doctor.id,
    )
    db.commit()
    return doctor


@router.delete("/doctors/{doctor_id}", status_code=204)
def archive_doctor(
    doctor_id: int,
    user: AdminUser,
    reauthenticated: ReauthenticatedUser,
    db: Session = Depends(get_db),
):
    if reauthenticated.id != user.id:
        raise HTTPException(status_code=403, detail="Re-authentication token mismatch")
    doctor = db.get(User, doctor_id)
    if not doctor or doctor.role != Role.DOCTOR or doctor.clinic_id != user.clinic_id:
        raise HTTPException(status_code=404, detail="Doctor not found")
    doctor.status = EntityStatus.ARCHIVED
    doctor.deleted_at = datetime.now(timezone.utc)
    audit(
        db,
        actor=user,
        action="ADMIN_ARCHIVED_DOCTOR",
        target_type="user",
        target_id=doctor.id,
    )
    db.commit()


@router.post("/doctors/{doctor_id}/reset-password", response_model=AccountCreated)
def reset_doctor_password(
    doctor_id: int,
    payload: PasswordReset,
    user: AdminUser,
    db: Session = Depends(get_db),
):
    doctor = db.get(User, doctor_id)
    if not doctor or doctor.role != Role.DOCTOR or doctor.clinic_id != user.clinic_id:
        raise HTTPException(status_code=404, detail="Doctor not found")
    password = reset_password(db, user, doctor, payload.temporary_password)
    db.commit()
    return AccountCreated(
        id=doctor.id,
        username=doctor.username,
        role=doctor.role,
        temporary_password=password,
        password_expires_at=doctor.temporary_password_expires_at,
    )


@router.get("/clinic-stats")
def clinic_stats(user: AdminUser, db: Session = Depends(get_db)):
    doctors = db.scalars(
        select(User.id).where(
            User.clinic_id == user.clinic_id, User.role == Role.DOCTOR
        )
    ).all()
    patient_links = (
        db.scalar(
            select(func.count(DoctorPatient.id)).where(
                DoctorPatient.clinic_id == user.clinic_id
            )
        )
        or 0
    )
    return {
        "doctor_count": len(doctors),
        "patient_assignments": patient_links,
        "users_by_role": aggregate_counts(db, user.clinic_id),
    }


@router.get("/activity-logs")
def activity_logs(
    user: AdminUser,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=250),
    offset: int = Query(0, ge=0, le=100000),
):
    return db.scalars(
        select(AuditLog)
        .where(AuditLog.clinic_id == user.clinic_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()


@router.get("/support-tickets")
def support_tickets(
    user: AdminUser,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100000),
):
    return db.scalars(
        select(SupportTicket)
        .where(SupportTicket.clinic_id == user.clinic_id)
        .order_by(SupportTicket.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
