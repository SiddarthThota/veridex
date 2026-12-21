"""Deterministic canonical serialization and SHA-256 hashing for tamper-evident audit events."""

import enum
import hashlib
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

GENESIS_HASH = "0" * 64
CURRENT_SCHEMA_VERSION = 1
CURRENT_HASH_VERSION = 1

# Defense-in-depth key denylist to prevent accidental persistence of credentials/tokens
FORBIDDEN_PAYLOAD_KEYS = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "password_hash",
        "new_password",
        "current_password",
        "access_token",
        "refresh_token",
        "token",
        "raw_token",
        "jwt",
        "bearer",
        "secret",
        "secret_key",
        "client_secret",
        "private_key",
        "reset_token",
        "verification_token",
        "invitation_token",
        "csrf_token",
        "session_id",
        "api_key",
        "authorization",
        "cookie",
    }
)


def _format_utc_datetime(dt: datetime) -> str:
    """Format a timezone-aware datetime as canonical UTC ISO-8601."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Naive datetime is not allowed in canonical audit serialization")
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonicalize_value(value: Any) -> Any:
    """Recursively convert values into a deterministic JSON-safe representation.

    Rejects floats (to avoid precision/representation ambiguity), naive datetimes,
    forbidden credential keys, and unsupported object types.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        raise ValueError("Unsupported float in canonical audit payload; use Decimal, int, or string")
    if isinstance(value, uuid.UUID):
        return str(value).lower()
    if isinstance(value, datetime):
        return _format_utc_datetime(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite Decimal is not allowed in canonical audit payload")
        normalized = value.normalize()
        # Avoid scientific notation like 1E+2 by formatting fixed-point when possible
        return format(normalized, "f") if "E" not in str(normalized) else str(normalized)
    if isinstance(value, enum.Enum):
        return canonicalize_value(value.value)
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for k in sorted(value.keys(), key=str):
            if not isinstance(k, str):
                raise ValueError(f"Audit payload dictionary keys must be strings, got {type(k).__name__}")
            if k.lower() in FORBIDDEN_PAYLOAD_KEYS:
                raise ValueError(f"Forbidden sensitive key '{k}' in audit payload")
            result[k] = canonicalize_value(value[k])
        return result
    if isinstance(value, (list, tuple)):
        return [canonicalize_value(item) for item in value]

    raise ValueError(f"Unsupported type '{type(value).__name__}' in canonical audit payload")


def canonical_json_bytes(data: Any) -> bytes:
    """Serialize already-canonicalized data into deterministic UTF-8 JSON bytes."""
    return json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")


def compute_event_hash(
    *,
    organization_id: uuid.UUID,
    sequence_number: int,
    event_type: str,
    actor_type: str,
    actor_user_id: uuid.UUID | None,
    actor_display: str | None,
    resource_type: str,
    resource_id: str | None,
    payload: dict[str, Any],
    occurred_at: datetime,
    prev_hash: str,
    schema_version: int = CURRENT_SCHEMA_VERSION,
    hash_version: int = CURRENT_HASH_VERSION,
) -> str:
    """Compute the SHA-256 hex digest of a canonical audit event envelope."""
    envelope = {
        "schema_version": schema_version,
        "hash_version": hash_version,
        "organization_id": str(organization_id).lower(),
        "sequence_number": sequence_number,
        "event_type": event_type,
        "actor_type": actor_type,
        "actor_user_id": str(actor_user_id).lower() if actor_user_id is not None else None,
        "actor_display": actor_display,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "payload": canonicalize_value(payload),
        "occurred_at": _format_utc_datetime(occurred_at),
        "prev_hash": prev_hash,
    }
    return hashlib.sha256(canonical_json_bytes(envelope)).hexdigest()
