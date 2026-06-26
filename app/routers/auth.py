from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.dependencies import CurrentUser
from app.models import Consent, EntityStatus, Role, SessionToken, User
from app.schemas import (
    ChangePasswordRequest,
    ConsentRequest,
    LoginRequest,
    MFAConfirmRequest,
    RefreshRequest,
    TokenResponse,
    UserOut,
)
from app.security import (
    create_token,
    decode_token,
    decrypt_text,
    encrypt_text,
    generate_mfa_secret,
    hash_password,
    hash_token,
    mfa_uri,
    verify_mfa,
    verify_password,
)
from app.security_controls import (
    add_alert,
    client_ip,
    enforce_rate_limit,
    limiter,
    login_cooldown_seconds,
    record_login_attempt,
    register_login_device,
)
from app.services import audit


router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
AUTH_FAILURE = "Authentication failed"
DUMMY_PASSWORD_HASH = hash_password("TimingProtection123!")


class ReauthenticateRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


def _set_access_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        "access_token",
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_minutes * 60,
        path="/",
    )


def _issue_tokens(db: Session, user: User, request: Request) -> TokenResponse:
    access, access_exp = create_token(
        user.id,
        user.role.value,
        "access",
        timedelta(minutes=settings.access_token_minutes),
    )
    refresh, refresh_exp = create_token(
        user.id, user.role.value, "refresh", timedelta(days=settings.refresh_token_days)
    )
    db.add_all(
        [
            SessionToken(
                user_id=user.id,
                token_hash=hash_token(access),
                token_type="access",
                expires_at=access_exp,
                ip_address=client_ip(request),
                user_agent=request.headers.get("user-agent"),
            ),
            SessionToken(
                user_id=user.id,
                token_hash=hash_token(refresh),
                token_type="refresh",
                expires_at=refresh_exp,
                ip_address=client_ip(request),
                user_agent=request.headers.get("user-agent"),
            ),
        ]
    )
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        force_password_change=user.force_password_change,
        role=user.role,
    )


def _authentication_failed(
    db: Session,
    *,
    request: Request,
    username: str,
    user: User | None,
    failure_code: str,
) -> None:
    now = datetime.now(timezone.utc)
    record_login_attempt(
        db,
        request=request,
        username=username,
        user=user,
        succeeded=False,
        failure_code=failure_code,
    )
    ip_failures = limiter.consume(f"login-failure-ip:{client_ip(request)}", 5, 900)
    account_failures = limiter.consume(
        f"login-failure-account:{username.casefold().strip()}", 5, 900
    )
    global_failures = limiter.consume("login-failure-global", 50, 300)
    if user:
        user.failed_login_count += 1
        cooldown = login_cooldown_seconds(user.failed_login_count)
        if cooldown:
            user.locked_until = now + timedelta(seconds=cooldown)
    if ip_failures.count == 5 or account_failures.count == 5:
        add_alert(
            db,
            alert_type="BRUTE_FORCE_THRESHOLD",
            severity="HIGH",
            summary="Repeated authentication failures reached the configured threshold",
            request=request,
            user=user,
        )
    if global_failures.count == 50:
        add_alert(
            db,
            alert_type="FAILED_LOGIN_SURGE",
            severity="CRITICAL",
            summary="Fifty failed logins were observed within five minutes",
            request=request,
        )
    audit(
        db,
        action="LOGIN_FAILED",
        actor=user,
        status_value="FAILED",
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        details={"failure_code": failure_code},
    )
    db.commit()


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    username = payload.username.casefold().strip()
    enforce_rate_limit(
        request,
        scope="login-ip",
        limit=10,
        window_seconds=900,
    )
    enforce_rate_limit(
        request,
        scope="login-account",
        limit=10,
        window_seconds=900,
        identity=username,
    )
    user = db.scalar(select(User).where(User.username == username))
    password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
    password_valid = verify_password(payload.password, password_hash)
    now = datetime.now(timezone.utc)
    locked = False
    if user and user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        locked = locked_until > now
    active = bool(user and user.status == EntityStatus.ACTIVE and not user.deleted_at)
    if not user or not password_valid or not active or locked:
        _authentication_failed(
            db,
            request=request,
            username=username,
            user=user,
            failure_code="INVALID_CREDENTIALS",
        )
        raise HTTPException(status_code=401, detail=AUTH_FAILURE)
    if user.temporary_password_expires_at and user.force_password_change:
        expires = user.temporary_password_expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < now:
            _authentication_failed(
                db,
                request=request,
                username=username,
                user=user,
                failure_code="TEMPORARY_PASSWORD_EXPIRED",
            )
            raise HTTPException(status_code=401, detail=AUTH_FAILURE)
    if user.mfa_enabled:
        secret = decrypt_text(user.mfa_secret_encrypted)
        if not payload.mfa_code or not verify_mfa(secret, payload.mfa_code):
            _authentication_failed(
                db,
                request=request,
                username=username,
                user=user,
                failure_code="MFA_FAILED",
            )
            raise HTTPException(status_code=401, detail=AUTH_FAILURE)
    if user.role == Role.CEO and settings.ceo_allowed_ips:
        if client_ip(request) not in settings.ceo_allowed_ips:
            add_alert(
                db,
                alert_type="UNKNOWN_CEO_IP",
                severity="CRITICAL",
                summary="CEO login was attempted from a non-allowlisted IP",
                request=request,
                user=user,
            )
            record_login_attempt(
                db,
                request=request,
                username=username,
                user=user,
                succeeded=False,
                failure_code="IP_NOT_ALLOWED",
            )
            db.commit()
            raise HTTPException(status_code=401, detail=AUTH_FAILURE)
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    register_login_device(db, request, user)
    record_login_attempt(
        db,
        request=request,
        username=username,
        user=user,
        succeeded=True,
    )
    tokens = _issue_tokens(db, user, request)
    audit(
        db,
        action="LOGIN_SUCCESS",
        actor=user,
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    _set_access_cookie(response, tokens.access_token)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    payload: RefreshRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="token-refresh", limit=20, window_seconds=900)
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid refresh token") from exc
    session = db.scalar(
        select(SessionToken).where(
            SessionToken.token_hash == hash_token(payload.refresh_token),
            SessionToken.token_type == "refresh",
            SessionToken.revoked_at.is_(None),
        )
    )
    if not session:
        raise HTTPException(status_code=401, detail="Refresh session is not active")
    user = db.get(User, int(decoded["sub"]))
    if not user or user.status != EntityStatus.ACTIVE:
        raise HTTPException(status_code=401, detail="Account is not active")
    session.revoked_at = datetime.now(timezone.utc)
    tokens = _issue_tokens(db, user, request)
    db.commit()
    _set_access_cookie(response, tokens.access_token)
    return tokens


@router.post("/logout", status_code=204)
def logout(response: Response, user: CurrentUser, db: Session = Depends(get_db)):
    db.execute(
        update(SessionToken)
        .where(SessionToken.user_id == user.id, SessionToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    audit(db, action="LOGOUT", actor=user)
    db.commit()
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("csrf_token", path="/")


@router.post("/reauthenticate")
def reauthenticate(payload: ReauthenticateRequest, user: CurrentUser):
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail=AUTH_FAILURE)
    if user.mfa_enabled:
        secret = decrypt_text(user.mfa_secret_encrypted)
        if not payload.mfa_code or not verify_mfa(secret, payload.mfa_code):
            raise HTTPException(status_code=401, detail=AUTH_FAILURE)
    token, expires_at = create_token(
        user.id,
        user.role.value,
        "reauth",
        timedelta(minutes=5),
    )
    return {"reauth_token": token, "expires_at": expires_at}


@router.post("/change-password", status_code=204)
def change_password(
    payload: ChangePasswordRequest, user: CurrentUser, db: Session = Depends(get_db)
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    try:
        user.password_hash = hash_password(
            payload.new_password,
            username=user.username,
            full_name=user.full_name,
            email=user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    user.force_password_change = False
    user.temporary_password_expires_at = None
    audit(
        db, action="PASSWORD_CHANGED", actor=user, target_type="user", target_id=user.id
    )
    db.commit()


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.post("/mfa/setup")
def setup_mfa(user: CurrentUser):
    if user.mfa_enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled")
    secret = generate_mfa_secret()
    return {"secret": secret, "provisioning_uri": mfa_uri(secret, user.username)}


@router.post("/mfa/confirm", status_code=204)
def confirm_mfa(
    payload: MFAConfirmRequest, user: CurrentUser, db: Session = Depends(get_db)
):
    if not verify_mfa(payload.secret, payload.code):
        raise HTTPException(status_code=400, detail="Invalid MFA code")
    user.mfa_secret_encrypted = encrypt_text(payload.secret)
    user.mfa_enabled = True
    audit(db, action="MFA_ENABLED", actor=user, target_type="user", target_id=user.id)
    db.commit()


@router.post("/consents", status_code=204)
def record_consent(
    payload: ConsentRequest,
    request: Request,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(Consent).where(
            Consent.user_id == user.id,
            Consent.consent_type == payload.consent_type,
            Consent.version == payload.version,
        )
    )
    if existing:
        existing.accepted = payload.accepted
        existing.accepted_at = datetime.now(timezone.utc)
    else:
        db.add(
            Consent(
                user_id=user.id,
                consent_type=payload.consent_type,
                version=payload.version,
                accepted=payload.accepted,
                ip_address=client_ip(request),
            )
        )
    audit(db, action="CONSENT_RECORDED", actor=user, details=payload.model_dump())
    db.commit()
