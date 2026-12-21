"""Tamper-evident audit module."""

from app.audit.hashing import (
    CURRENT_HASH_VERSION,
    CURRENT_SCHEMA_VERSION,
    GENESIS_HASH,
    canonicalize_value,
    compute_event_hash,
)
from app.audit.models import ActorType, AuditChainHead, AuditEvent
from app.audit.service import AuditService, AuditVerificationResult, audit_service

__all__ = [
    "ActorType",
    "AuditChainHead",
    "AuditEvent",
    "AuditService",
    "AuditVerificationResult",
    "CURRENT_HASH_VERSION",
    "CURRENT_SCHEMA_VERSION",
    "GENESIS_HASH",
    "audit_service",
    "canonicalize_value",
    "compute_event_hash",
]
