from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import EntityStatus, Role, SessionToken, User
from app.security import decode_token, hash_token
from app.services import assert_same_clinic


settings = get_settings()
bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def get_current_user(
    request: Request,
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
    access_token: Annotated[str | None, Cookie()] = None,
) -> User:
    token = credentials.credentials if credentials else access_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    try:
        payload = decode_token(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
    session = db.scalar(
        select(SessionToken).where(
            SessionToken.token_hash == hash_token(token),
            SessionToken.token_type == "access",
            SessionToken.revoked_at.is_(None),
            SessionToken.expires_at > datetime.now(timezone.utc),
        )
    )
    if not session:
        raise HTTPException(status_code=401, detail="Session is not active")
    idle_cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=settings.session_idle_minutes
    )
    if as_utc(session.last_seen_at) < idle_cutoff:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=401, detail="Session expired due to inactivity")
    user = db.get(User, int(payload["sub"]))
    if not user or user.status != EntityStatus.ACTIVE or user.deleted_at:
        raise HTTPException(status_code=401, detail="Account is not active")
    session.last_seen_at = datetime.now(timezone.utc)
    request.state.user_id = user.id
    request.state.user_role = user.role.value
    db.commit()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role, require_mfa: bool = False):
    def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        if settings.app_env == "production" and require_mfa and not user.mfa_enabled:
            raise HTTPException(status_code=428, detail="MFA setup is required")
        return user

    return dependency


def require_ceo(request: Request, user: CurrentUser) -> User:
    if user.role != Role.CEO:
        raise HTTPException(status_code=403, detail="CEO permission required")
    if settings.app_env == "production" and not user.mfa_enabled:
        raise HTTPException(status_code=428, detail="CEO MFA setup is required")
    if settings.ceo_allowed_ips:
        client_ip = request.client.host if request.client else ""
        if client_ip not in settings.ceo_allowed_ips:
            raise HTTPException(status_code=403, detail="Access denied")
    return user


def require_admin(user: CurrentUser) -> User:
    if user.role != Role.CLINIC_ADMIN:
        raise HTTPException(status_code=403, detail="Clinic Admin permission required")
    if settings.app_env == "production" and not user.mfa_enabled:
        raise HTTPException(status_code=428, detail="Clinic Admin MFA setup is required")
    return user


def require_recent_reauth(
    user: CurrentUser,
    x_reauth_token: Annotated[str | None, Header()] = None,
) -> User:
    if not x_reauth_token:
        raise HTTPException(status_code=428, detail="Recent authentication is required")
    try:
        payload = decode_token(x_reauth_token, expected_type="reauth")
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=428, detail="Recent authentication is required"
        ) from exc
    if int(payload["sub"]) != user.id:
        raise HTTPException(status_code=403, detail="Re-authentication token mismatch")
    return user


CEOUser = Annotated[User, Depends(require_ceo)]
AdminUser = Annotated[User, Depends(require_admin)]
DoctorUser = Annotated[
    User, Depends(require_roles(Role.DOCTOR, require_mfa=True))
]
PatientUser = Annotated[User, Depends(require_roles(Role.PATIENT))]
SupportUser = Annotated[User, Depends(require_roles(Role.SUPPORT, Role.CEO))]
ReauthenticatedUser = Annotated[User, Depends(require_recent_reauth)]


def scoped_user(db: DB, current: CurrentUser, user_id: int) -> User:
    target = db.get(User, user_id)
    if not target or target.deleted_at:
        raise HTTPException(status_code=404, detail="User not found")
    assert_same_clinic(current, target.clinic_id)
    return target
