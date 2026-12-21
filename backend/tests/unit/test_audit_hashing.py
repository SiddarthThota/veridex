"""Unit tests for canonical audit serialization and SHA-256 event hashing."""

import uuid
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.audit.hashing import GENESIS_HASH, canonicalize_value, compute_event_hash
from app.audit.models import ActorType


def test_canonical_serialization_determinism() -> None:
    """Equivalent structures with different key order, timezone offsets, or UUID casing serialize identically."""
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    dt_utc = datetime(2026, 12, 20, 12, 0, 0, 123456, tzinfo=UTC)
    dt_plus2 = dt_utc.astimezone(timezone(timedelta(hours=2)))

    h1 = compute_event_hash(
        organization_id=org_id,
        sequence_number=1,
        event_type="USER_REGISTERED",
        actor_type=ActorType.USER.value,
        actor_user_id=user_id,
        actor_display="alice@example.com",
        resource_type="USER",
        resource_id=str(user_id),
        payload={"b": 2, "a": {"z": Decimal("10.500"), "y": True}},
        occurred_at=dt_utc,
        prev_hash=GENESIS_HASH,
    )
    h2 = compute_event_hash(
        organization_id=uuid.UUID(str(org_id).upper()),
        sequence_number=1,
        event_type="USER_REGISTERED",
        actor_type=ActorType.USER.value,
        actor_user_id=user_id,
        actor_display="alice@example.com",
        resource_type="USER",
        resource_id=str(user_id),
        payload={"a": {"y": True, "z": Decimal("10.5")}, "b": 2},
        occurred_at=dt_plus2,
        prev_hash=GENESIS_HASH,
    )
    assert h1 == h2
    assert len(h1) == 64


def test_hash_sensitivity_to_payload_prev_hash_and_metadata() -> None:
    """Any change to payload, prev_hash, sequence, or metadata changes the SHA-256 digest."""
    org_id = uuid.uuid4()
    dt = datetime(2026, 12, 20, 12, 0, 0, tzinfo=UTC)
    base_kwargs = {
        "organization_id": org_id,
        "sequence_number": 1,
        "event_type": "POLICY_CREATED",
        "actor_type": ActorType.USER.value,
        "actor_user_id": None,
        "actor_display": "admin@example.com",
        "resource_type": "POLICY",
        "resource_id": "pol-1",
        "payload": {"name": "Block Shell"},
        "occurred_at": dt,
        "prev_hash": GENESIS_HASH,
    }
    base_hash = compute_event_hash(**base_kwargs)  # type: ignore[arg-type]

    assert compute_event_hash(**{**base_kwargs, "payload": {"name": "Allow Shell"}}) != base_hash  # type: ignore[arg-type]
    assert compute_event_hash(**{**base_kwargs, "prev_hash": "a" * 64}) != base_hash  # type: ignore[arg-type]
    assert compute_event_hash(**{**base_kwargs, "sequence_number": 2}) != base_hash  # type: ignore[arg-type]
    assert compute_event_hash(**{**base_kwargs, "event_type": "POLICY_UPDATED"}) != base_hash  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_value",
    [
        1.25,
        Decimal("NaN"),
        Decimal("Infinity"),
        datetime(2026, 12, 20, 12, 0, 0),  # naive datetime
        {1: "non-string-key"},
        object(),
    ],
)
def test_canonicalize_rejects_unsupported_or_ambiguous_values(bad_value: object) -> None:
    """Canonicalizer rejects floats, non-finite Decimals, naive datetimes, non-string keys, and objects."""
    with pytest.raises(ValueError):
        canonicalize_value(bad_value)


@pytest.mark.parametrize(
    "forbidden_key",
    [
        "password",
        "password_hash",
        "passwd",
        "PWD",
        "access_token",
        "refresh_token",
        "invitation_token",
        "jwt",
        "Bearer",
        "private_key",
        "client_secret",
        "session_id",
        "CSRF_TOKEN",
        "secret_key",
    ],
)
def test_canonicalize_rejects_forbidden_secret_keys(forbidden_key: str) -> None:
    """Defense-in-depth guard rejects sensitive credential/token keys in audit payloads (case-insensitive, nested)."""
    with pytest.raises(ValueError, match="Forbidden sensitive key"):
        canonicalize_value({"nested": {forbidden_key: "leaked-value"}})
