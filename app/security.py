from __future__ import annotations

import base64
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash

from app.config import get_settings


settings = get_settings()
password_hasher = PasswordHash.recommended()
COMMON_PASSWORDS = {
    "password",
    "password123",
    "qwerty123",
    "admin123",
    "letmein",
    "welcome",
    "12345678",
    "123456789",
}
GENERIC_IDENTITY_WORDS = {
    "admin",
    "ceo",
    "doctor",
    "patient",
    "user",
    "workflow",
}


def validate_password_strength(
    password: str,
    *,
    username: str | None = None,
    full_name: str | None = None,
    email: str | None = None,
) -> None:
    if len(password) < 12 or len(password) > 256:
        raise ValueError("Password must contain 12 to 256 characters")
    if password.casefold() in COMMON_PASSWORDS:
        raise ValueError("Password is too common")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain a lowercase letter")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain an uppercase letter")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain a number")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must contain a special character")
    normalized = password.casefold()
    identity_tokens: set[str] = set()
    for raw in (username, email.split("@", 1)[0] if email else None, full_name):
        if not raw:
            continue
        identity_tokens.update(
            token.casefold()
            for token in re.split(r"[^A-Za-z0-9]+", raw)
            if len(token) >= 4
        )
    for token in identity_tokens - GENERIC_IDENTITY_WORDS:
        if token in normalized:
            raise ValueError("Password must not contain account identity data")


def hash_password(
    password: str,
    *,
    username: str | None = None,
    full_name: str | None = None,
    email: str | None = None,
) -> str:
    validate_password_strength(
        password,
        username=username,
        full_name=full_name,
        email=email,
    )
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password, password_hash)
    except Exception:
        return False


def generate_temporary_password() -> str:
    return f"{secrets.token_urlsafe(12)}Aa1!"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_token(
    user_id: int, role: str, token_type: str, expires_delta: timedelta
) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires_at = now + expires_delta
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": token_type,
        "jti": secrets.token_urlsafe(24),
        "iat": now,
        "exp": expires_at,
        "iss": settings.app_name,
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256"), expires_at


def decode_token(token: str, expected_type: str = "access") -> dict:
    payload = jwt.decode(
        token,
        settings.secret_key,
        algorithms=["HS256"],
        issuer=settings.app_name,
        options={"require": ["sub", "role", "type", "jti", "exp", "iat"]},
    )
    if payload["type"] != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload


def _fernet() -> Fernet:
    if settings.field_encryption_key:
        key = settings.field_encryption_key.encode("ascii")
    else:
        digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_text(value: str) -> bytes:
    return _fernet().encrypt(value.encode("utf-8"))


def decrypt_text(value: bytes | None) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value).decode("utf-8")
    except InvalidToken:
        return "[encrypted data unavailable]"


def generate_mfa_secret() -> str:
    return pyotp.random_base32()


def verify_mfa(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def mfa_uri(secret: str, username: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=username, issuer_name=settings.app_name
    )
