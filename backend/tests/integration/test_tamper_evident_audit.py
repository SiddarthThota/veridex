"""PostgreSQL integration tests for tamper-evident audit, concurrency, triggers, RBAC, and CLI."""

import asyncio
import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from typer.testing import CliRunner

from app.audit.hashing import FORBIDDEN_PAYLOAD_KEYS, GENESIS_HASH
from app.audit.models import ActorType, AuditChainHead, AuditEvent
from app.audit.service import audit_service
from app.cli import app as cli_app
from app.database.session import async_session_factory
from app.users.models import Organization, OrganizationStatus, Role, User, UserStatus


async def _create_org(db: AsyncSession, name: str = "AuditOrg") -> Organization:
    uid = uuid.uuid4().hex[:8]
    org = Organization(name=f"{name} {uid}", slug=f"audit-org-{uid}", status=OrganizationStatus.ACTIVE)
    db.add(org)
    await db.commit()
    await db.refresh(org)
    return org


async def _create_user_and_login(
    client: AsyncClient,
    db: AsyncSession,
    org_id: uuid.UUID,
    role: Role,
) -> tuple[User, dict[str, str]]:
    from app.auth.security import get_password_hash

    uid = uuid.uuid4().hex[:8]
    user = User(
        organization_id=org_id,
        email=f"audit_{role.value.lower()}_{uid}@example.com",
        display_name=f"{role.value} {uid}",
        password_hash=get_password_hash("AuditPass123!"),
        role=role,
        status=UserStatus.ACTIVE,
        is_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": user.email, "password": "AuditPass123!"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return user, {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_audit_append_genesis_sequence_and_rollback(db_session: AsyncSession) -> None:
    """Verify empty genesis check, sequential append, chain head, and transaction rollback."""
    org = await _create_org(db_session, "SeqOrg")
    org_id = org.id

    empty_res = await audit_service.verify_chain(db_session, org_id)
    assert empty_res.valid is True
    assert empty_res.checked_count == 0
    assert empty_res.head_hash == GENESIS_HASH

    ev1 = await audit_service.append_event(
        db_session,
        organization_id=org.id,
        event_type="TEST_EVENT_1",
        actor_type=ActorType.SYSTEM,
        resource_type="SYSTEM",
        payload={"step": 1},
    )
    ev2 = await audit_service.append_event(
        db_session,
        organization_id=org.id,
        event_type="TEST_EVENT_2",
        actor_type=ActorType.SYSTEM,
        resource_type="SYSTEM",
        payload={"step": 2},
    )
    await db_session.commit()

    assert ev1.sequence_number == 1
    assert ev1.prev_hash == GENESIS_HASH
    assert ev2.sequence_number == 2
    assert ev2.prev_hash == ev1.event_hash

    res = await audit_service.verify_chain(db_session, org.id)
    assert res.valid is True
    assert res.checked_count == 2
    assert res.head_hash == ev2.event_hash

    # Rollback atomicity: uncommitted append must not persist event or advance head
    await audit_service.append_event(
        db_session,
        organization_id=org_id,
        event_type="ROLLED_BACK_EVENT",
        actor_type=ActorType.SYSTEM,
        resource_type="SYSTEM",
        payload={"step": 3},
    )
    await db_session.rollback()

    after_rollback = await audit_service.verify_chain(db_session, org_id)
    assert after_rollback.valid is True
    assert after_rollback.checked_count == 2
    assert after_rollback.head_hash == ev2.event_hash


@pytest.mark.asyncio
async def test_concurrent_appends_across_sessions_and_orgs(db_session: AsyncSession) -> None:
    """Concurrent multi-session appends to the same org produce a contiguous, fork-free chain."""
    org1 = await _create_org(db_session, "ConcurrentOrg1")
    org2 = await _create_org(db_session, "ConcurrentOrg2")

    async def _append_in_own_session(org_id: uuid.UUID, idx: int) -> int:
        async with async_session_factory() as session:
            ev = await audit_service.append_event(
                session,
                organization_id=org_id,
                event_type="CONCURRENT_TEST",
                actor_type=ActorType.SYSTEM,
                resource_type="SYSTEM",
                payload={"worker": idx},
            )
            await session.commit()
            return ev.sequence_number

    tasks = [_append_in_own_session(org1.id, i) for i in range(10)] + [
        _append_in_own_session(org2.id, i) for i in range(5)
    ]
    seqs = await asyncio.gather(*tasks)

    assert sorted(seqs[:10]) == list(range(1, 11))
    assert sorted(seqs[10:]) == list(range(1, 6))

    res1 = await audit_service.verify_chain(db_session, org1.id)
    res2 = await audit_service.verify_chain(db_session, org2.id)
    assert res1.valid is True and res1.checked_count == 10
    assert res2.valid is True and res2.checked_count == 5


@pytest.mark.asyncio
async def test_postgresql_trigger_rejects_update_and_delete(db_session: AsyncSession) -> None:
    """PostgreSQL BEFORE UPDATE OR DELETE trigger rejects ordinary mutations on audit_events."""
    org = await _create_org(db_session, "TriggerOrg")
    ev = await audit_service.append_event(
        db_session,
        organization_id=org.id,
        event_type="IMMUTABLE_TEST",
        actor_type=ActorType.SYSTEM,
        resource_type="SYSTEM",
        payload={"ok": True},
    )
    await db_session.commit()
    ev_id = ev.id

    with pytest.raises(DBAPIError, match="append-only"):
        await db_session.execute(
            update(AuditEvent).where(AuditEvent.id == ev_id).values(event_type="TAMPERED")
        )
        await db_session.flush()
    await db_session.rollback()

    with pytest.raises(DBAPIError, match="append-only"):
        await db_session.execute(delete(AuditEvent).where(AuditEvent.id == ev_id))
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_tamper_detection_scenarios(db_session: AsyncSession) -> None:
    """Verify verify_chain detects payload, hash, prev_hash, sequence gap, and chain-head tampering."""
    org = await _create_org(db_session, "TamperDetectOrg")
    org_id = org.id
    events: list[AuditEvent] = []
    for i in range(3):
        events.append(
            await audit_service.append_event(
                db_session,
                organization_id=org_id,
                event_type=f"EVT_{i}",
                actor_type=ActorType.SYSTEM,
                resource_type="SYSTEM",
                payload={"index": i},
            )
        )
    await db_session.commit()
    ev1_id = events[1].id
    ev1_hash = events[1].event_hash
    ev1_prev_hash = events[1].prev_hash

    # Controlled trigger disable only inside isolated test DB to simulate privileged DB tampering
    async def _run_raw_tamper(sql_stmt: str, params: dict[str, object]) -> None:
        async with async_session_factory() as raw_sess:
            await raw_sess.execute(text("ALTER TABLE audit_events DISABLE TRIGGER trg_prevent_audit_event_mutation"))
            try:
                await raw_sess.execute(text(sql_stmt), params)
                await raw_sess.commit()
            finally:
                await raw_sess.execute(text("ALTER TABLE audit_events ENABLE TRIGGER trg_prevent_audit_event_mutation"))
                await raw_sess.commit()
        db_session.expire_all()

    # 1. Payload tampering on event 2
    await _run_raw_tamper(
        "UPDATE audit_events SET payload = CAST(:p AS jsonb) WHERE id = :id",
        {"p": json.dumps({"index": 999}), "id": ev1_id},
    )
    res_payload = await audit_service.verify_chain(db_session, org_id)
    assert res_payload.valid is False
    assert res_payload.first_broken_sequence == 2

    # Restore payload, then tamper event_hash on event 2
    await _run_raw_tamper(
        "UPDATE audit_events SET payload = CAST(:p AS jsonb), event_hash = :h WHERE id = :id",
        {"p": json.dumps({"index": 1}), "h": "f" * 64, "id": ev1_id},
    )
    res_hash = await audit_service.verify_chain(db_session, org_id)
    assert res_hash.valid is False
    assert res_hash.first_broken_sequence == 2

    # Restore event_hash, then tamper prev_hash on event 2
    await _run_raw_tamper(
        "UPDATE audit_events SET event_hash = :h, prev_hash = :ph WHERE id = :id",
        {"h": ev1_hash, "ph": "e" * 64, "id": ev1_id},
    )
    res_prev = await audit_service.verify_chain(db_session, org_id)
    assert res_prev.valid is False
    assert res_prev.first_broken_sequence == 2

    # Restore prev_hash, then delete middle event (sequence gap)
    await _run_raw_tamper(
        "UPDATE audit_events SET prev_hash = :ph WHERE id = :id",
        {"ph": ev1_prev_hash, "id": ev1_id},
    )
    await _run_raw_tamper("DELETE FROM audit_events WHERE id = :id", {"id": ev1_id})
    res_gap = await audit_service.verify_chain(db_session, org_id)
    assert res_gap.valid is False
    assert res_gap.first_broken_sequence == 2

    # Test chain-head mismatch on a fresh valid org
    org_head = await _create_org(db_session, "HeadMismatchOrg")
    await audit_service.append_event(
        db_session,
        organization_id=org_head.id,
        event_type="EVT_HEAD",
        actor_type=ActorType.SYSTEM,
        resource_type="SYSTEM",
        payload={},
    )
    await db_session.commit()

    await db_session.execute(
        update(AuditChainHead).where(AuditChainHead.organization_id == org_head.id).values(last_event_hash="0" * 64)
    )
    await db_session.commit()
    res_head = await audit_service.verify_chain(db_session, org_head.id)
    assert res_head.valid is False
    assert "Chain head mismatch" in res_head.detail


@pytest.mark.asyncio
async def test_audit_api_tenant_isolation_filtering_and_cli(client: AsyncClient, db_session: AsyncSession) -> None:
    """Verify tenant isolation, filtering/pagination totals, /verify RBAC, and CLI verify-audit."""
    org1 = await _create_org(db_session, "TenantOne")
    org2 = await _create_org(db_session, "TenantTwo")

    _, admin1_headers = await _create_user_and_login(client, db_session, org1.id, Role.ADMIN)
    _, viewer1_headers = await _create_user_and_login(client, db_session, org1.id, Role.VIEWER)
    _, admin2_headers = await _create_user_and_login(client, db_session, org2.id, Role.ADMIN)

    # Trigger an invitation event in org1 only
    inv_resp = await client.post(
        "/api/v1/users/invite",
        headers=admin1_headers,
        json={"email": f"newbie_{uuid.uuid4().hex[:6]}@example.com", "role": "VIEWER"},
    )
    assert inv_resp.status_code == 201

    # Org1 admin sees INVITATION_CREATED with accurate filtered total
    logs1 = await client.get("/api/v1/audit/logs?event_type=INVITATION_CREATED", headers=admin1_headers)
    assert logs1.status_code == 200
    body1 = logs1.json()
    assert body1["total"] == 1
    assert len(body1["items"]) == 1
    assert body1["items"][0]["event_type"] == "INVITATION_CREATED"

    # Org2 admin sees 0 INVITATION_CREATED events (cross-tenant isolation)
    logs2 = await client.get("/api/v1/audit/logs?event_type=INVITATION_CREATED", headers=admin2_headers)
    assert logs2.status_code == 200
    assert logs2.json()["total"] == 0
    assert logs2.json()["items"] == []

    # Verify endpoint RBAC & tenant scoping
    v_viewer = await client.get("/api/v1/audit/verify", headers=viewer1_headers)
    assert v_viewer.status_code == 403

    v_admin1 = await client.get("/api/v1/audit/verify", headers=admin1_headers)
    assert v_admin1.status_code == 200
    v1_json = v_admin1.json()
    assert v1_json["valid"] is True
    assert v1_json["checked_count"] >= 2  # login + invitation (+ viewer login)

    # Ensure zero forbidden secret keys exist in any persisted audit_events payload
    all_events = (
        await db_session.execute(select(AuditEvent).where(AuditEvent.organization_id == org1.id))
    ).scalars().all()
    for ev in all_events:
        payload_keys = {k.lower() for k in (ev.payload or {})}
        assert not (payload_keys & FORBIDDEN_PAYLOAD_KEYS), f"Sensitive key leaked into {ev.event_type}"

    # CLI verify-audit verification (run in thread so CliRunner's asyncio.run() has no active loop)
    runner = CliRunner()
    cli_res = await asyncio.to_thread(
        runner.invoke, cli_app, ["verify-audit", "--org-id", str(org1.id), "--json"]
    )
    assert cli_res.exit_code == 0, cli_res.output
    parsed = json.loads(cli_res.output)
    assert parsed["valid"] is True
    assert parsed["organizations"][0]["organization_id"] == str(org1.id)


@pytest.mark.asyncio
async def test_password_reset_audit_failure_not_swallowed(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Password reset persists AUTH_PASSWORD_RESET_REQUESTED and does not swallow audit DB errors."""
    org = await _create_org(db_session, "PwdResetAuditOrg")
    user, _ = await _create_user_and_login(client, db_session, org.id, Role.VIEWER)

    resp = await client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    assert resp.status_code == 200

    events = (
        await db_session.execute(
            select(AuditEvent).where(
                AuditEvent.organization_id == org.id,
                AuditEvent.event_type == "AUTH_PASSWORD_RESET_REQUESTED",
            )
        )
    ).scalars().all()
    assert len(events) == 1

    async def _failing_append(*args: object, **kwargs: object) -> None:
        raise RuntimeError("Simulated audit persistence outage")

    monkeypatch.setattr(audit_service, "append_event", _failing_append)
    with pytest.raises(RuntimeError, match="Simulated audit persistence outage"):
        await client.post("/api/v1/auth/forgot-password", json={"email": user.email})


@pytest.mark.asyncio
async def test_tool_access_grant_and_revoke_emit_audit_events(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Granting and revoking agent tool access emit non-duplicated audit events with intact chain."""
    org = await _create_org(db_session, "ToolPermAuditOrg")
    _, admin_headers = await _create_user_and_login(client, db_session, org.id, Role.ADMIN)

    uid = uuid.uuid4().hex[:6]
    agent_resp = await client.post(
        "/api/v1/agents",
        headers=admin_headers,
        json={
            "name": f"Agent {uid}",
            "slug": f"agent-{uid}",
            "environment": "DEVELOPMENT",
            "risk_tier": "LOW",
            "model_provider": "openai",
            "model_name": "gpt-4o",
        },
    )
    assert agent_resp.status_code == 201
    agent_id = agent_resp.json()["id"]

    tool_resp = await client.post(
        "/api/v1/tools",
        headers=admin_headers,
        json={
            "name": f"Tool {uid}",
            "slug": f"tool-{uid}",
            "risk_level": "LOW",
            "access_type": "READ",
            "reversibility": "REVERSIBLE",
            "data_classification": "INTERNAL",
            "approval_requirement": "NOT_REQUIRED",
        },
    )
    assert tool_resp.status_code == 201
    tool_id = tool_resp.json()["id"]

    # Grant twice -> only 1 TOOL_ACCESS_GRANTED event
    g1 = await client.post(f"/api/v1/agents/{agent_id}/tools/{tool_id}", headers=admin_headers)
    assert g1.status_code == 201
    g2 = await client.post(f"/api/v1/agents/{agent_id}/tools/{tool_id}", headers=admin_headers)
    assert g2.status_code == 201

    # Revoke
    r1 = await client.delete(f"/api/v1/agents/{agent_id}/tools/{tool_id}", headers=admin_headers)
    assert r1.status_code == 204

    granted = await client.get("/api/v1/audit/logs?event_type=TOOL_ACCESS_GRANTED", headers=admin_headers)
    assert granted.status_code == 200
    assert granted.json()["total"] == 1

    revoked = await client.get("/api/v1/audit/logs?event_type=TOOL_ACCESS_REVOKED", headers=admin_headers)
    assert revoked.status_code == 200
    assert revoked.json()["total"] == 1

    verify = await client.get("/api/v1/audit/verify", headers=admin_headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True


@pytest.mark.asyncio
async def test_inactive_organization_rejected_on_authenticated_endpoint(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Users belonging to an INACTIVE organization receive 401 on protected endpoints."""
    org = await _create_org(db_session, "InactiveCheckOrg")
    org_id = org.id
    _, headers = await _create_user_and_login(client, db_session, org_id, Role.ADMIN)

    ok_resp = await client.get("/api/v1/organizations/my", headers=headers)
    assert ok_resp.status_code == 200

    await db_session.execute(
        update(Organization).where(Organization.id == org_id).values(status=OrganizationStatus.INACTIVE)
    )
    await db_session.commit()

    denied_resp = await client.get("/api/v1/organizations/my", headers=headers)
    assert denied_resp.status_code == 401
    assert "Inactive organization" in denied_resp.json()["detail"]


@pytest.mark.asyncio
async def test_verify_chain_rejects_unsupported_schema_and_hash_versions(db_session: AsyncSession) -> None:
    """verify_chain returns valid=False for unsupported schema_version or hash_version."""
    org = await _create_org(db_session, "VersionCheckOrg")
    org_id = org.id
    ev = await audit_service.append_event(
        db_session,
        organization_id=org_id,
        event_type="VERSION_TEST",
        actor_type=ActorType.SYSTEM,
        resource_type="SYSTEM",
        payload={"ok": True},
    )
    await db_session.commit()
    ev_id = ev.id

    async with async_session_factory() as raw_sess:
        await raw_sess.execute(text("ALTER TABLE audit_events DISABLE TRIGGER trg_prevent_audit_event_mutation"))
        try:
            await raw_sess.execute(
                text("UPDATE audit_events SET schema_version = 99 WHERE id = :id"), {"id": ev_id}
            )
            await raw_sess.commit()
        finally:
            await raw_sess.execute(text("ALTER TABLE audit_events ENABLE TRIGGER trg_prevent_audit_event_mutation"))
            await raw_sess.commit()
    db_session.expire_all()

    res_schema = await audit_service.verify_chain(db_session, org_id)
    assert res_schema.valid is False
    assert "Unsupported audit version" in res_schema.detail

    async with async_session_factory() as raw_sess:
        await raw_sess.execute(text("ALTER TABLE audit_events DISABLE TRIGGER trg_prevent_audit_event_mutation"))
        try:
            await raw_sess.execute(
                text("UPDATE audit_events SET schema_version = 1, hash_version = 99 WHERE id = :id"), {"id": ev_id}
            )
            await raw_sess.commit()
        finally:
            await raw_sess.execute(text("ALTER TABLE audit_events ENABLE TRIGGER trg_prevent_audit_event_mutation"))
            await raw_sess.commit()
    db_session.expire_all()

    res_hash = await audit_service.verify_chain(db_session, org_id)
    assert res_hash.valid is False
    assert "Unsupported audit version" in res_hash.detail
