"""User management API routes."""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import ActorType
from app.audit.service import audit_service
from app.auth.deps import RequireRole
from app.auth.security import get_password_hash
from app.auth.service import auth_service
from app.common.config import get_settings
from app.common.redis import get_redis_client
from app.database.session import get_db
from app.users.models import InvitationStatus, Organization, Role, User, UserStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])


async def _get_safe_redis() -> Redis | None:
    """Safely obtain Redis client without raising if unconfigured."""
    try:
        return await get_redis_client()
    except Exception as exc:
        logger.debug("Optional Redis client unavailable: %s", exc)
        return None


class UserResponse(BaseModel):
    """User response schema."""

    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    email: str
    display_name: str
    role: str
    status: str
    is_verified: bool = True

    class Config:
        from_attributes = True


class UserCreateRequest(BaseModel):
    """Schema for creating a new user by an administrator."""

    email: str = Field(..., min_length=3, max_length=255)
    display_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    role: Role = Field(default=Role.VIEWER)


class UserUpdateRequest(BaseModel):
    """Schema for updating an existing user."""

    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: Role | None = None
    status: UserStatus | None = None
    is_verified: bool | None = None


class InviteUserRequest(BaseModel):
    """Schema for inviting a new user to the organization."""

    email: str = Field(..., min_length=3, max_length=255)
    role: Role = Field(default=Role.VIEWER)


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str


class InvitationResponse(BaseModel):
    """Invitation dispatch response schema."""

    id: UUID | None = None
    invitation_token: str
    email: str
    role: str
    status: str = "PENDING"
    expires_in_days: int
    expires_at: datetime | None = None
    email_delivered: bool = True
    message: str


class InvitationDetailResponse(BaseModel):
    """Detailed invitation response."""

    id: UUID
    organization_id: UUID
    email: str
    role: str
    status: str
    invited_by_id: UUID
    created_at: datetime
    expires_at: datetime

    class Config:
        from_attributes = True


class InvitationListResponse(BaseModel):
    """Paginated invitation list response."""

    items: list[InvitationDetailResponse]
    total: int


async def _serialize_user_response(db: AsyncSession, user: User) -> UserResponse:
    org_name = None
    if user.organization_id:
        org = await db.get(Organization, user.organization_id)
        if org:
            org_name = org.name

    return UserResponse(
        id=user.id,
        organization_id=user.organization_id,
        organization_name=org_name,
        email=user.email,
        display_name=user.display_name,
        role=user.role.value if hasattr(user.role, "value") else str(user.role),
        status=user.status.value if hasattr(user.status, "value") else str(user.status),
        is_verified=user.is_verified,
    )


@router.get("", response_model=list[UserResponse])
async def list_users(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN, Role.SECURITY_ANALYST, Role.AUDITOR]))],
    role_filter: Annotated[Role | None, Query(alias="role")] = None,
    status_filter: Annotated[UserStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> Sequence[UserResponse]:
    """List users in the organization with optional filtering."""
    stmt = select(User).where(User.organization_id == current_user.organization_id)

    if role_filter is not None:
        stmt = stmt.where(User.role == role_filter)
    if status_filter is not None:
        stmt = stmt.where(User.status == status_filter)
    if search:
        search_pattern = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            func.lower(User.email).like(search_pattern) | func.lower(User.display_name).like(search_pattern)
        )

    stmt = stmt.order_by(User.created_at.desc())
    result = await db.execute(stmt)
    users = result.scalars().all()

    # Pre-fetch organization name
    org = await db.get(Organization, current_user.organization_id)
    org_name = org.name if org else None

    return [
        UserResponse(
            id=u.id,
            organization_id=u.organization_id,
            organization_name=org_name,
            email=u.email,
            display_name=u.display_name,
            role=u.role.value if hasattr(u.role, "value") else str(u.role),
            status=u.status.value if hasattr(u.status, "value") else str(u.status),
            is_verified=u.is_verified,
        )
        for u in users
    ]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
) -> UserResponse:
    """Create a new user within the administrator's organization (ADMIN only)."""
    email_clean = payload.email.strip().lower()

    # Check for existing email across the platform
    stmt = select(User).where(User.email == email_clean)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{email_clean}' already exists",
        )

    user = User(
        organization_id=current_user.organization_id,
        email=email_clean,
        display_name=payload.display_name.strip(),
        password_hash=get_password_hash(payload.password),
        role=payload.role,
        status=UserStatus.ACTIVE,
        is_verified=True,  # Admin-created users are pre-verified
    )
    db.add(user)
    await db.flush()
    await audit_service.append_event(
        db,
        organization_id=current_user.organization_id,
        event_type="USER_CREATED",
        actor_type=ActorType.USER,
        actor_user_id=current_user.id,
        actor_display=current_user.email,
        resource_type="USER",
        resource_id=str(user.id),
        payload={"created_email": user.email, "role": user.role.value},
    )
    await db.refresh(user)
    return await _serialize_user_response(db, user)


@router.post("/invite", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_user(
    payload: InviteUserRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
) -> InvitationResponse:
    """Invite a new user to join the administrator's organization (ADMIN only)."""
    settings = get_settings()
    invitation, raw_token, delivery = await auth_service.create_invitation(
        db=db,
        admin_user=current_user,
        email=payload.email,
        role=payload.role,
    )
    return InvitationResponse(
        id=invitation.id,
        invitation_token=raw_token,
        email=invitation.email,
        role=invitation.role.value,
        status=invitation.status.value,
        expires_in_days=settings.invitation_expire_days,
        expires_at=invitation.expires_at,
        email_delivered=delivery.success,
        message=f"Invitation successfully dispatched to {invitation.email}",
    )


@router.get("/invitations", response_model=InvitationListResponse)
async def list_invitations(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
    status_filter: Annotated[
        InvitationStatus | None,
        Query(alias="status", description="Filter by invitation status"),
    ] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
) -> InvitationListResponse:
    """List all invitations for the administrator's organization (ADMIN only)."""
    items, total = await auth_service.list_invitations(
        db=db,
        admin_user=current_user,
        status_filter=status_filter,
        skip=skip,
        limit=limit,
    )
    return InvitationListResponse(
        items=[
            InvitationDetailResponse(
                id=inv.id,
                organization_id=inv.organization_id,
                email=inv.email,
                role=inv.role.value,
                status=inv.status.value,
                invited_by_id=inv.invited_by_id,
                created_at=inv.created_at,
                expires_at=inv.expires_at,
            )
            for inv in items
        ],
        total=total,
    )


@router.delete("/invitations/{invitation_id}", response_model=MessageResponse)
async def revoke_invitation(
    invitation_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
) -> MessageResponse:
    """Revoke a pending invitation (ADMIN only)."""
    inv = await auth_service.revoke_invitation(
        db=db,
        admin_user=current_user,
        invitation_id=invitation_id,
    )
    return MessageResponse(message=f"Invitation for {inv.email} has been revoked")


@router.post("/invitations/{invitation_id}/resend", response_model=InvitationResponse)
async def resend_invitation(
    invitation_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
) -> InvitationResponse:
    """Resend an invitation with token rotation (ADMIN only)."""
    settings = get_settings()
    inv, raw_token, delivery = await auth_service.resend_invitation(
        db=db,
        admin_user=current_user,
        invitation_id=invitation_id,
    )
    return InvitationResponse(
        id=inv.id,
        invitation_token=raw_token,
        email=inv.email,
        role=inv.role.value,
        status=inv.status.value,
        expires_in_days=settings.invitation_expire_days,
        expires_at=inv.expires_at,
        email_delivered=delivery.success,
        message=f"Invitation re-dispatched to {inv.email}",
    )


@router.post("/{user_id}/revoke-sessions", response_model=MessageResponse)
async def revoke_user_sessions(
    user_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
) -> MessageResponse:
    """Revoke all active sessions for a user within the organization (ADMIN only)."""
    redis = await _get_safe_redis()

    await auth_service.revoke_user_sessions_by_admin(
        redis=redis,
        db=db,
        admin_user=current_user,
        target_user_id=user_id,
    )
    return MessageResponse(message=f"All active sessions for user {user_id} have been revoked")


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN, Role.SECURITY_ANALYST, Role.AUDITOR]))],
) -> UserResponse:
    """Get user details by ID within the current organization."""
    stmt = select(User).where(User.id == user_id, User.organization_id == current_user.organization_id)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found in current organization",
        )
    return await _serialize_user_response(db, user)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    payload: UserUpdateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(RequireRole([Role.ADMIN]))],
) -> UserResponse:
    """Update user role, display name, status, or verification (ADMIN only)."""
    stmt = select(User).where(User.id == user_id, User.organization_id == current_user.organization_id)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found in current organization",
        )

    # Protect against self-deactivation or self-demotion
    if user.id == current_user.id:
        if payload.status == UserStatus.INACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot deactivate their own account",
            )
        if payload.role is not None and payload.role != Role.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot demote their own account",
            )

    # Protect against accidental removal or deactivation of the last active organization administrator
    is_demoting_admin = user.role == Role.ADMIN and payload.role is not None and payload.role != Role.ADMIN
    is_deactivating_admin = user.role == Role.ADMIN and payload.status == UserStatus.INACTIVE

    if is_demoting_admin or is_deactivating_admin:
        admin_count_stmt = select(func.count()).select_from(User).where(
            User.organization_id == current_user.organization_id,
            User.role == Role.ADMIN,
            User.status == UserStatus.ACTIVE,
        )
        active_admins = (await db.execute(admin_count_stmt)).scalar() or 0
        if active_admins <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate or demote the sole active administrator of the organization",
            )

    prev_role = user.role
    prev_status = user.status

    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.status is not None:
        user.status = payload.status
    if payload.is_verified is not None:
        user.is_verified = payload.is_verified

    if payload.role is not None and payload.role != prev_role:
        await audit_service.append_event(
            db,
            organization_id=current_user.organization_id,
            event_type="USER_ROLE_CHANGED",
            actor_type=ActorType.USER,
            actor_user_id=current_user.id,
            actor_display=current_user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={
                "target_email": user.email,
                "previous_role": prev_role.value,
                "new_role": payload.role.value,
            },
        )
    if payload.status is not None and payload.status != prev_status:
        await audit_service.append_event(
            db,
            organization_id=current_user.organization_id,
            event_type="USER_STATUS_CHANGED",
            actor_type=ActorType.USER,
            actor_user_id=current_user.id,
            actor_display=current_user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={
                "target_email": user.email,
                "previous_status": prev_status.value,
                "new_status": payload.status.value,
            },
        )

    await db.flush()
    await db.refresh(user)
    return await _serialize_user_response(db, user)
