from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException, Request
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Role, User
from app.models_security import LoginAttempt, LoginDevice, SecurityAlert


logger = logging.getLogger("endoscan.security")
settings = get_settings()
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
PRIVILEGED_ROLES = {Role.CEO, Role.CLINIC_ADMIN, Role.DOCTOR}


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    count: int
    retry_after: int


class RateLimiter:
    def __init__(self) -> None:
        self._redis: Redis | None = None
        self._redis_disabled_until = 0.0
        self._memory: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def _redis_client(self) -> Redis | None:
        now = time.monotonic()
        if now < self._redis_disabled_until:
            return None
        if self._redis is None:
            self._redis = Redis.from_url(
                settings.redis_url,
                socket_connect_timeout=0.15,
                socket_timeout=0.15,
                decode_responses=True,
            )
        return self._redis

    def consume(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        redis_client = self._redis_client()
        if redis_client is not None:
            try:
                namespaced = f"endoscan:limit:{key}"
                pipeline = redis_client.pipeline()
                pipeline.incr(namespaced)
                pipeline.ttl(namespaced)
                count, ttl = pipeline.execute()
                if ttl < 0:
                    redis_client.expire(namespaced, window_seconds)
                    ttl = window_seconds
                return RateLimitResult(count <= limit, int(count), max(1, int(ttl)))
            except RedisError:
                self._redis_disabled_until = time.monotonic() + 30
                logger.warning("rate_limit_redis_unavailable")
        return self._consume_memory(key, limit, window_seconds)

    def _consume_memory(
        self, key: str, limit: int, window_seconds: int
    ) -> RateLimitResult:
        now = time.monotonic()
        with self._lock:
            count, expires_at = self._memory.get(key, (0, now + window_seconds))
            if expires_at <= now:
                count, expires_at = 0, now + window_seconds
            count += 1
            self._memory[key] = (count, expires_at)
            if len(self._memory) > 10000:
                self._memory = {
                    item_key: value
                    for item_key, value in self._memory.items()
                    if value[1] > now
                }
        return RateLimitResult(
            count <= limit,
            count,
            max(1, int(expires_at - now)),
        )

    def reset_for_tests(self) -> None:
        with self._lock:
            self._memory.clear()
        redis_client = self._redis_client()
        if redis_client is None:
            return
        try:
            for key in redis_client.scan_iter("endoscan:limit:*"):
                redis_client.delete(key)
        except RedisError:
            self._redis_disabled_until = time.monotonic() + 30


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    limit: int,
    window_seconds: int,
    identity: str | int | None = None,
) -> RateLimitResult:
    subject = str(identity) if identity is not None else client_ip(request)
    result = limiter.consume(f"{scope}:{subject}", limit, window_seconds)
    if not result.allowed:
        raise HTTPException(
            status_code=429,
            detail="Request limit exceeded. Try again later.",
            headers={"Retry-After": str(result.retry_after)},
        )
    return result


def csrf_token() -> str:
    return secrets.token_urlsafe(32)


def validate_csrf(request: Request) -> None:
    if request.method not in UNSAFE_METHODS:
        return
    if not request.cookies.get("access_token"):
        return
    if request.headers.get("authorization"):
        return
    cookie_token = request.cookies.get("csrf_token", "")
    header_token = request.headers.get("x-csrf-token", "")
    if not cookie_token or not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(status_code=403, detail="CSRF validation failed")


def stable_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="ignore")).hexdigest()


def device_fingerprint(request: Request) -> str:
    raw = "|".join(
        [
            request.headers.get("user-agent", ""),
            request.headers.get("accept-language", ""),
            request.headers.get("sec-ch-ua-platform", ""),
        ]
    )
    return stable_hash(raw)


def add_alert(
    db: Session,
    *,
    alert_type: str,
    severity: str,
    summary: str,
    request: Request | None = None,
    user: User | None = None,
    details: dict | None = None,
) -> SecurityAlert:
    row = SecurityAlert(
        alert_type=alert_type,
        severity=severity,
        user_id=user.id if user else None,
        clinic_id=user.clinic_id if user else None,
        ip_address=client_ip(request) if request else None,
        request_id=getattr(request.state, "request_id", None) if request else None,
        summary=summary,
        details=details or {},
    )
    db.add(row)
    return row


def record_login_attempt(
    db: Session,
    *,
    request: Request,
    username: str,
    user: User | None,
    succeeded: bool,
    failure_code: str | None = None,
) -> None:
    db.add(
        LoginAttempt(
            user_id=user.id if user else None,
            username_hash=stable_hash(username.casefold().strip()),
            ip_address=client_ip(request),
            user_agent_hash=stable_hash(request.headers.get("user-agent", "")),
            succeeded=succeeded,
            failure_code=failure_code,
        )
    )


def register_login_device(db: Session, request: Request, user: User) -> bool:
    fingerprint = device_fingerprint(request)
    row = db.scalar(
        select(LoginDevice).where(
            LoginDevice.user_id == user.id,
            LoginDevice.fingerprint_hash == fingerprint,
        )
    )
    now = datetime.now(timezone.utc)
    new_device = row is None
    if row is None:
        row = LoginDevice(
            user_id=user.id,
            fingerprint_hash=fingerprint,
            first_ip=client_ip(request),
            last_ip=client_ip(request),
            user_agent=request.headers.get("user-agent", "")[:1000],
        )
        db.add(row)
    else:
        row.last_ip = client_ip(request)
        row.last_seen_at = now
    if new_device and user.role in PRIVILEGED_ROLES:
        add_alert(
            db,
            alert_type="NEW_PRIVILEGED_DEVICE",
            severity="HIGH",
            summary="Privileged account signed in from a new device",
            request=request,
            user=user,
        )
    return new_device


def login_cooldown_seconds(failure_count: int) -> int:
    if failure_count >= 15:
        return 3600
    if failure_count >= 10:
        return 900
    if failure_count >= 8:
        return 300
    if failure_count >= 5:
        return 60
    return 0


def global_api_limit() -> int:
    return max(1, int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "300")))


def doctor_daily_analysis_limit() -> int:
    return max(1, int(os.getenv("DOCTOR_DAILY_ANALYSIS_LIMIT", "100")))

