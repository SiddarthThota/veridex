"""Security utility functions for password hashing and JWT tokens."""

import hashlib
import secrets
import types
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
from jose import jwt
from passlib.context import CryptContext

from app.common.config import get_settings

# Compatibility patch: passlib 1.7.4 attempts to access bcrypt.__about__.__version__
if not hasattr(bcrypt, "__about__"):
    bcrypt.__about__ = types.SimpleNamespace(__version__=getattr(bcrypt, "__version__", "4.2.0"))  # type: ignore[attr-defined]

# Using bcrypt as requested in the pyproject.toml dependencies
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
settings = get_settings()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Generate a hash for a plain password."""
    return pwd_context.hash(password)


def create_access_token(
    subject: str | Any,
    expires_delta: timedelta | None = None,
    jti: str | None = None,
) -> str:
    """Create a JWT access token containing subject, expiration, issued-at, and unique jti."""
    now = datetime.now(UTC)
    expire = now + expires_delta if expires_delta else now + timedelta(minutes=settings.access_token_expire_minutes)
    token_jti = jti or str(uuid.uuid4())
    to_encode = {
        "exp": expire,
        "iat": now,
        "sub": str(subject),
        "jti": token_jti,
        "type": "access",
    }
    encoded_jwt: str = jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)
    return encoded_jwt


def create_refresh_token(
    subject: str | Any,
    expires_delta: timedelta | None = None,
    jti: str | None = None,
) -> str:
    """Create a JWT refresh token containing subject, expiration, issued-at, and unique jti."""
    now = datetime.now(UTC)
    expire = now + expires_delta if expires_delta else now + timedelta(minutes=settings.refresh_token_expire_minutes)
    token_jti = jti or str(uuid.uuid4())
    to_encode = {
        "exp": expire,
        "iat": now,
        "sub": str(subject),
        "jti": token_jti,
        "type": "refresh",
    }
    encoded_jwt: str = jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)
    return encoded_jwt


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token payload."""
    payload: dict[str, Any] = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    return payload


def hash_invitation_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for persistent invitation token matching."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def generate_invitation_token() -> tuple[str, str]:
    """Generate a high-entropy URL-safe invitation token and its persistent SHA-256 hash."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_invitation_token(raw_token)
    return raw_token, token_hash


