"""Authentication API routes."""

import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import ActorType
from app.audit.service import audit_service
from app.auth.deps import get_current_user, oauth2_scheme
from app.auth.security import verify_password
from app.auth.service import auth_service
from app.common.redis import get_redis_client
from app.database.session import get_db
from app.users.models import Organization, User, UserStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


async def _get_safe_redis() -> Redis | None:
    """Safely obtain Redis client without raising if unconfigured."""
    try:
        return await get_redis_client()
    except Exception as exc:
        logger.debug("Optional Redis client unavailable: %s", exc)
        return None


# --- Schemas ---


class TokenResponse(BaseModel):
    """OAuth2 access and refresh token response."""

    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"  # noqa: S105
    expires_in: int = 1800


class UserResponse(BaseModel):
    """User response schema."""

    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    email: str
    display_name: str
    role: str
    status: str
    is_verified: bool = False
    email_delivered: bool = True
    email_delivery_message: str | None = None

    class Config:
        from_attributes = True


class RegisterRequest(BaseModel):
    """Schema for public user registration."""

    email: str = Field(..., min_length=3, max_length=255)
    display_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    password_confirm: str = Field(..., min_length=8, max_length=128)
    organization_name: str | None = Field(default=None, max_length=255)
    invitation_token: str | None = Field(default=None, max_length=255)


class VerifyEmailRequest(BaseModel):
    """Schema to verify user email address."""

    token: str = Field(..., min_length=10)


class ResendVerificationRequest(BaseModel):
    """Schema to request another email verification message."""

    email: str = Field(..., min_length=3, max_length=255)


class RefreshTokenRequest(BaseModel):
    """Schema for refresh token rotation."""

    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    """Schema to request password recovery email."""

    email: str = Field(..., min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    """Schema to confirm password reset."""

    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)
    new_password_confirm: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    """Schema for authenticated user changing password."""

    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)
    new_password_confirm: str = Field(..., min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    """Schema for authenticated user updating profile attributes."""

    display_name: str = Field(..., min_length=1, max_length=255)


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str


class InvitationVerificationResponse(BaseModel):
    """Schema for public invitation token verification."""

    valid: bool
    reason: str | None = None
    email: str | None = None
    role: str | None = None
    organization_name: str | None = None
    organization_id: str | None = None
    expires_at: str | None = None


async def _serialize_user_response(
    db: AsyncSession,
    user: User,
    email_delivered: bool = True,
    email_delivery_message: str | None = None,
) -> UserResponse:
    """Helper to serialize user with organization name and truthful delivery status."""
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
        email_delivered=email_delivered,
        email_delivery_message=email_delivery_message,
    )


# --- Endpoints ---


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    """Register a new user account with email verification and organization binding."""
    redis = await _get_safe_redis()

    user, delivery_result = await auth_service.register_user(
        db=db,
        redis=redis,
        email=payload.email,
        display_name=payload.display_name,
        password=payload.password,
        password_confirm=payload.password_confirm,
        organization_name=payload.organization_name,
        invitation_token=payload.invitation_token,
    )
    delivery_msg = (
        "Verification email dispatched successfully."
        if delivery_result.success
        else (delivery_result.error or "Verification email delivery failed.")
    )
    return await _serialize_user_response(
        db,
        user,
        email_delivered=delivery_result.success,
        email_delivery_message=delivery_msg,
    )


@router.get("/invitations/{token}", response_model=InvitationVerificationResponse)
async def verify_invitation(
    token: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvitationVerificationResponse:
    """Public endpoint to verify an invitation token before registration."""
    data = await auth_service.verify_invitation_token(db=db, raw_token=token)
    return InvitationVerificationResponse(**data)


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Verify email address using single-use verification token."""
    redis = await _get_safe_redis()

    await auth_service.verify_email(redis, db, payload.token)
    return MessageResponse(message="Email address verified successfully. You may now sign in.")


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    payload: ResendVerificationRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Resend email verification message for an unverified account."""
    redis = await _get_safe_redis()

    res = await auth_service.resend_verification(redis, db, payload.email)
    return MessageResponse(message=res["message"])


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Authenticate with email and password, returning access and refresh tokens."""
    redis = await _get_safe_redis()

    # 1. Check rate limit / brute-force lockout
    try:
        await auth_service.check_login_rate_limit(redis, form_data.username)
    except HTTPException:
        locked_user = (
            await db.execute(select(User).where(User.email == form_data.username.strip().lower()))
        ).scalar_one_or_none()
        if locked_user is not None:
            await audit_service.append_event(
                db,
                organization_id=locked_user.organization_id,
                event_type="AUTH_ACCOUNT_LOCKED",
                actor_type=ActorType.USER,
                actor_user_id=locked_user.id,
                actor_display=locked_user.email,
                resource_type="USER",
                resource_id=str(locked_user.id),
                payload={"reason": "too_many_failed_attempts"},
            )
            await db.commit()
        raise

    # 2. Look up user by email
    stmt = select(User).where(User.email == form_data.username.strip().lower())
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.password_hash):
        await auth_service.record_failed_login(redis, form_data.username)
        if user is not None:
            await audit_service.append_event(
                db,
                organization_id=user.organization_id,
                event_type="AUTH_LOGIN_FAILED",
                actor_type=ActorType.USER,
                actor_user_id=user.id,
                actor_display=user.email,
                resource_type="USER",
                resource_id=str(user.id),
                payload={"reason": "invalid_credentials"},
            )
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Check email verification status
    if not user.is_verified:
        await auth_service.record_failed_login(redis, form_data.username)
        await audit_service.append_event(
            db,
            organization_id=user.organization_id,
            event_type="AUTH_LOGIN_FAILED",
            actor_type=ActorType.USER,
            actor_user_id=user.id,
            actor_display=user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={"reason": "unverified_email"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account email is not verified. Please verify your email before logging in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Check account status
    if user.status != UserStatus.ACTIVE:
        await audit_service.append_event(
            db,
            organization_id=user.organization_id,
            event_type="AUTH_LOGIN_FAILED",
            actor_type=ActorType.USER,
            actor_user_id=user.id,
            actor_display=user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={"reason": "inactive_account"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user account. Please contact an administrator.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 5. Clear failed logins upon success
    await auth_service.clear_failed_logins(redis, form_data.username)

    # 6. Update last_login_at timestamp and record audit event
    user.last_login_at = datetime.now(UTC)
    await audit_service.append_event(
        db,
        organization_id=user.organization_id,
        event_type="AUTH_LOGIN_SUCCESS",
        actor_type=ActorType.USER,
        actor_user_id=user.id,
        actor_display=user.email,
        resource_type="USER",
        resource_id=str(user.id),
        payload={"role": user.role.value},
    )
    await db.commit()

    # 7. Issue access and refresh tokens
    tokens = await auth_service.create_tokens(redis, user)
    return TokenResponse(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=tokens["expires_in"],
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    payload: RefreshTokenRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Rotate refresh token and issue new access token."""
    redis = await _get_safe_redis()

    tokens = await auth_service.rotate_refresh_token(redis, db, payload.refresh_token)
    return TokenResponse(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=tokens["expires_in"],
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    current_user: Annotated[User, Depends(get_current_user)],
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Log out user and blacklist active access token in Redis."""
    redis = await _get_safe_redis()

    await auth_service.revoke_token(redis, token)
    await audit_service.append_event(
        db,
        organization_id=current_user.organization_id,
        event_type="AUTH_LOGOUT",
        actor_type=ActorType.USER,
        actor_user_id=current_user.id,
        actor_display=current_user.email,
        resource_type="USER",
        resource_id=str(current_user.id),
        payload={"scope": "current_session"},
    )
    return MessageResponse(message="Successfully logged out and session revoked")


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Initiate self-service password recovery."""
    redis = await _get_safe_redis()

    res = await auth_service.request_password_reset(redis, db, payload.email)
    return MessageResponse(message=res["message"])


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Complete password reset using single-use token."""
    redis = await _get_safe_redis()

    res = await auth_service.confirm_password_reset(
        redis=redis,
        db=db,
        token=payload.token,
        new_password=payload.new_password,
        new_password_confirm=payload.new_password_confirm,
    )
    return MessageResponse(message=res["message"])


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    """Change password for the currently authenticated user."""
    redis = await _get_safe_redis()

    res = await auth_service.change_password(
        redis=redis,
        db=db,
        user=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        new_password_confirm=payload.new_password_confirm,
    )
    return MessageResponse(message=res["message"])


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    """Get the currently authenticated user profile."""
    return await _serialize_user_response(db, current_user)


@router.patch("/me", response_model=UserResponse)
async def update_my_profile(
    payload: UpdateProfileRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    """Update profile attributes for the currently authenticated user."""
    updated_user = await auth_service.update_profile(
        db=db,
        user=current_user,
        display_name=payload.display_name,
    )
    return await _serialize_user_response(db, updated_user)
