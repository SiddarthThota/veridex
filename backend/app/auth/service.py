"""Authentication, user onboarding, and session lifecycle service."""

import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import ActorType
from app.audit.service import audit_service
from app.auth.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_invitation_token,
    get_password_hash,
    hash_invitation_token,
    verify_password,
)
from app.common.config import get_settings
from app.common.email import EmailDeliveryResult, email_service
from app.common.logging import get_logger
from app.users.models import (
    Invitation,
    InvitationStatus,
    Organization,
    OrganizationStatus,
    Role,
    User,
    UserStatus,
)

logger = get_logger("veridex.auth.service")
settings = get_settings()

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
PASSWORD_SPECIAL_CHARS = re.compile(r"[!@#$%^&*(),.?\":{}|<>\-_]")


def validate_email_format(email: str) -> str:
    """Validate and normalize email address."""
    clean = email.strip().lower()
    if not clean or len(clean) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address must be between 1 and 255 characters",
        )
    if not EMAIL_REGEX.match(clean):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email address format",
        )
    return clean


def validate_password_strength(password: str) -> None:
    """Validate password meets enterprise security complexity standards."""
    if len(password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters in length",
        )
    if len(password) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must not exceed 128 characters",
        )
    if not re.search(r"[a-z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one lowercase letter",
        )
    if not re.search(r"[A-Z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one uppercase letter",
        )
    if not re.search(r"\d", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one number",
        )
    if not PASSWORD_SPECIAL_CHARS.search(password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one special character (!@#$%^&*(),.?\":{}|<>-)",
        )


class AuthService:
    """Service handling registration, verification, token rotation, and revocations."""

    # --- 1. User Registration & Onboarding ---

    async def register_user(
        self,
        db: AsyncSession,
        redis: Redis | None,
        email: str,
        display_name: str,
        password: str,
        password_confirm: str,
        organization_name: str | None = None,
        invitation_token: str | None = None,
    ) -> tuple[User, EmailDeliveryResult]:
        """Register a new user account with email verification and organization binding."""
        # 1. Validate inputs
        email_clean = validate_email_format(email)
        display_name_clean = display_name.strip()
        if not display_name_clean or len(display_name_clean) > 255:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Display name must be between 1 and 255 characters",
            )

        if password != password_confirm:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password and confirmation do not match",
            )
        validate_password_strength(password)

        # 2. Check for duplicate email across platform
        stmt = select(User).where(User.email == email_clean)
        existing_user = (await db.execute(stmt)).scalar_one_or_none()
        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User with this email address already exists",
            )

        # 3. Resolve Organization and Assigned Role
        org: Organization | None = None
        assigned_role: Role

        invitation: Invitation | None = None
        if invitation_token and invitation_token.strip():
            raw_token = invitation_token.strip()
            token_hash = hash_invitation_token(raw_token)

            inv_stmt = select(Invitation).where(Invitation.token_hash == token_hash).with_for_update()
            invitation = (await db.execute(inv_stmt)).scalar_one_or_none()

            if not invitation:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid or unrecognized invitation token",
                )
            if invitation.status != InvitationStatus.PENDING:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid, expired, or already-used invitation token ({invitation.status.value.lower()})",
                )
            if invitation.expires_at <= datetime.now(UTC):
                invitation.status = InvitationStatus.EXPIRED
                await audit_service.append_event(
                    db,
                    organization_id=invitation.organization_id,
                    event_type="INVITATION_EXPIRED",
                    actor_type=ActorType.SYSTEM,
                    resource_type="INVITATION",
                    resource_id=str(invitation.id),
                    payload={"email": invitation.email, "role": invitation.role.value},
                )
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invitation has expired. Please ask your administrator to send a new invitation.",
                )
            if invitation.email.strip().lower() != email_clean:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invitation token is bound to a different email address",
                )

            target_org = await db.get(Organization, invitation.organization_id)
            if not target_org or target_org.status != OrganizationStatus.ACTIVE:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Inviting organization is inactive or not found",
                )

            org = target_org
            assigned_role = invitation.role
            invitation.status = InvitationStatus.ACCEPTED

        else:
            # Individual mode: create a dedicated personal workspace where the creator is ADMIN
            if organization_name and organization_name.strip():
                org_name = organization_name.strip()
            else:
                org_name = f"{display_name_clean}'s Workspace"

            base_slug = re.sub(r"[^a-z0-9]+", "-", org_name.lower()).strip("-")
            if not base_slug:
                base_slug = "workspace"
            slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"

            org = Organization(
                name=org_name,
                slug=slug,
                status=OrganizationStatus.ACTIVE,
            )
            db.add(org)
            await db.flush()
            assigned_role = Role.ADMIN

        # 4. Create user record with is_verified = False
        hashed = get_password_hash(password)
        new_user = User(
            organization_id=org.id,
            email=email_clean,
            display_name=display_name_clean,
            password_hash=hashed,
            status=UserStatus.ACTIVE,
            role=assigned_role,
            is_verified=False,
        )
        db.add(new_user)
        await db.flush()
        await audit_service.append_event(
            db,
            organization_id=org.id,
            event_type="USER_REGISTERED",
            actor_type=ActorType.USER,
            actor_user_id=new_user.id,
            actor_display=new_user.email,
            resource_type="USER",
            resource_id=str(new_user.id),
            payload={
                "email": new_user.email,
                "role": assigned_role.value,
                "onboarding_mode": "invitation" if invitation is not None else "personal_workspace",
            },
        )
        if invitation is not None:
            await audit_service.append_event(
                db,
                organization_id=org.id,
                event_type="INVITATION_ACCEPTED",
                actor_type=ActorType.USER,
                actor_user_id=new_user.id,
                actor_display=new_user.email,
                resource_type="INVITATION",
                resource_id=str(invitation.id),
                payload={"email": invitation.email, "role": invitation.role.value},
            )
        await db.commit()
        await db.refresh(new_user)

        # 5. Generate email verification token and dispatch email
        delivery_result = EmailDeliveryResult(success=True)
        if redis:
            verify_token = secrets.token_urlsafe(32)
            verify_ttl = settings.email_verification_expire_hours * 3600
            await redis.setex(f"auth:verify_email:{verify_token}", verify_ttl, str(new_user.id))
            await redis.setex(f"auth:user_verify_token:{new_user.id}", verify_ttl, verify_token)
            delivery_result = await email_service.send_verification_email(
                to_email=new_user.email,
                display_name=new_user.display_name,
                verification_token=verify_token,
            )
            if not delivery_result.success:
                logger.error(
                    "verification_email_delivery_failed",
                    user_id=str(new_user.id),
                    recipient=new_user.email,
                    error_code=delivery_result.error_code,
                )

        logger.info(
            "user_registered_successfully",
            user_id=str(new_user.id),
            email=new_user.email,
            organization_id=str(new_user.organization_id),
            role=new_user.role.value,
            is_verified=new_user.is_verified,
            email_delivered=delivery_result.success,
        )
        return new_user, delivery_result

    # --- 2. Email Verification ---

    async def verify_email(
        self,
        redis: Redis | None,
        db: AsyncSession,
        token: str,
    ) -> User:
        """Verify user email address using single-use verification token."""
        if not redis:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Verification service temporarily unavailable",
            )
        token_key = f"auth:verify_email:{token.strip()}"
        user_id_str = await redis.get(token_key)
        if not user_id_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid, expired, or already-used email verification token",
            )

        # Consume token immediately (single-use guarantee)
        await redis.delete(token_key)
        await redis.delete(f"auth:user_verify_token:{user_id_str}")

        user_uuid = uuid.UUID(user_id_str)
        user = await db.get(User, user_uuid)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found",
            )

        user.is_verified = True
        await audit_service.append_event(
            db,
            organization_id=user.organization_id,
            event_type="AUTH_EMAIL_VERIFIED",
            actor_type=ActorType.USER,
            actor_user_id=user.id,
            actor_display=user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={"email": user.email},
        )
        await db.commit()
        await db.refresh(user)

        logger.info("user_email_verified_successfully", user_id=str(user.id), email=user.email)
        return user

    async def resend_verification(
        self,
        redis: Redis | None,
        db: AsyncSession,
        email: str,
    ) -> dict[str, Any]:
        """Resend email verification token for an unverified user account with rate limiting."""
        email_clean = email.strip().lower()
        stmt = select(User).where(User.email == email_clean)
        user = (await db.execute(stmt)).scalar_one_or_none()

        # If user not found: enumeration-resistant message
        if not user:
            return {
                "message": (
                    "If an unverified account with that email exists, "
                    "verification instructions have been dispatched."
                ),
                "delivered": True,
            }

        # If user is already verified: inform caller directly
        if user.is_verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This account has already been verified. You may sign in directly.",
            )

        if user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive or suspended. Please contact your administrator.",
            )

        if not redis:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Verification service temporarily unavailable",
            )

        # Rate Limiting: 60-second cooldown per account
        cooldown_key = f"auth:resend_cooldown:{user.id}"
        if await redis.get(cooldown_key):
            ttl = await redis.ttl(cooldown_key)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {max(1, ttl)} seconds before requesting another verification email.",
            )

        # Rate Limiting: Maximum 5 resends per hour
        hourly_key = f"auth:resend_count:{user.id}"
        resend_count = await redis.incr(hourly_key)
        if resend_count == 1:
            await redis.expire(hourly_key, 3600)
        elif resend_count > 5:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many verification requests. Please try again in 1 hour.",
            )

        # Invalidate any existing verification token for this user
        old_token = await redis.get(f"auth:user_verify_token:{user.id}")
        if old_token:
            old_token_str = old_token.decode() if isinstance(old_token, bytes) else str(old_token)
            await redis.delete(f"auth:verify_email:{old_token_str}")

        # Generate fresh verification token
        verify_token = secrets.token_urlsafe(32)
        verify_ttl = settings.email_verification_expire_hours * 3600
        await redis.setex(f"auth:verify_email:{verify_token}", verify_ttl, str(user.id))
        await redis.setex(f"auth:user_verify_token:{user.id}", verify_ttl, verify_token)
        # Set 60-second cooldown
        await redis.setex(cooldown_key, 60, "1")

        # Dispatch email
        delivery_result = await email_service.send_verification_email(
            to_email=user.email,
            display_name=user.display_name,
            verification_token=verify_token,
        )

        if not delivery_result.success:
            logger.error(
                "resend_verification_delivery_failed",
                user_id=str(user.id),
                recipient=user.email,
                error_code=delivery_result.error_code,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    f"Failed to deliver verification email: {delivery_result.error}. "
                    "Please verify your mail configuration or try again later."
                ),
            )

        return {
            "message": "Verification instructions have been dispatched to your email address.",
            "delivered": True,
        }

    # --- 3. Rate Limiting & Brute-Force Defense ---

    async def check_login_rate_limit(self, redis: Redis | None, identifier: str) -> None:
        """Check if an account or IP is temporarily locked out due to failed attempts."""
        if not redis:
            return
        key = f"auth:failed_attempts:{identifier.strip().lower()}"
        try:
            attempts_raw = await redis.get(key)
            if attempts_raw and int(attempts_raw) >= 5:
                ttl = await redis.ttl(key)
                minutes_remaining = max(1, (ttl + 59) // 60)
                detail_msg = (
                    "Too many consecutive failed login attempts. Account temporarily locked. "
                    f"Try again in {minutes_remaining} minutes."
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail_msg,
                )
        except HTTPException:
            raise
        except Exception as exc:
            logger.debug("Rate limit check non-fatal error: %s", exc)

    async def record_failed_login(self, redis: Redis | None, identifier: str) -> None:
        """Increment failed login attempts counter with 15-minute expiration."""
        if not redis:
            return
        key = f"auth:failed_attempts:{identifier.strip().lower()}"
        try:
            val = await redis.incr(key)
            if val == 1:
                await redis.expire(key, 900)  # 15 minutes lockout window
        except Exception as exc:
            logger.debug("Failed login recording error: %s", exc)

    async def clear_failed_logins(self, redis: Redis | None, identifier: str) -> None:
        """Clear failed login counter upon successful authentication."""
        if not redis:
            return
        key = f"auth:failed_attempts:{identifier.strip().lower()}"
        try:
            await redis.delete(key)
        except Exception as exc:
            logger.debug("Failed login reset error: %s", exc)

    # --- 4. Token Lifecycle, Rotation & Revocation ---

    async def create_tokens(self, redis: Redis | None, user: User) -> dict[str, Any]:
        """Create paired access and refresh tokens with tracking in Redis."""
        jti_access = str(uuid.uuid4())
        jti_refresh = str(uuid.uuid4())

        access_token = create_access_token(subject=str(user.id), jti=jti_access)
        refresh_token = create_refresh_token(subject=str(user.id), jti=jti_refresh)

        if redis:
            try:
                refresh_ttl = settings.refresh_token_expire_minutes * 60
                await redis.setex(f"auth:refresh_token:{jti_refresh}", refresh_ttl, str(user.id))
            except Exception as exc:
                logger.debug("Redis refresh token save non-fatal error: %s", exc)

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",  # nosec B105
            "expires_in": settings.access_token_expire_minutes * 60,
        }

    async def rotate_refresh_token(
        self,
        redis: Redis | None,
        db: AsyncSession,
        refresh_token: str,
    ) -> dict[str, Any]:
        """Single-use refresh token rotation with replay detection."""
        try:
            claims = decode_token(refresh_token)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from None

        if claims.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token provided is not a refresh token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        jti = claims.get("jti")
        user_id_str = claims.get("sub")
        if not jti or not user_id_str:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Malformed token claims",
            )

        if redis:
            try:
                key = f"auth:refresh_token:{jti}"
                recorded_user = await redis.get(key)
                if not recorded_user:
                    await self.revoke_all_user_sessions(redis, user_id_str)
                    logger.warning("refresh_token_replay_attack_detected", user_id=user_id_str, jti=jti)
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Refresh token replay detected. All sessions revoked for security.",
                    )
                await redis.delete(key)
            except HTTPException:
                raise
            except Exception as exc:
                logger.debug("Redis token rotation check: %s", exc)

        user_uuid = uuid.UUID(user_id_str)
        stmt = select(User).where(User.id == user_uuid)
        user = (await db.execute(stmt)).scalar_one_or_none()
        if not user or user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or not found",
            )

        return await self.create_tokens(redis, user)

    async def revoke_token(self, redis: Redis | None, token: str) -> None:
        """Blacklist access or refresh token in Redis until expiration."""
        if not redis:
            return
        try:
            claims = decode_token(token)
            jti = claims.get("jti")
            exp = claims.get("exp")
            if jti and exp:
                now_ts = datetime.now(UTC).timestamp()
                remaining = max(60, int(exp - now_ts))
                await redis.setex(f"auth:blacklist:{jti}", remaining, "revoked")
                logger.info("token_revoked_successfully", jti=jti, ttl=remaining)
        except Exception as exc:
            logger.debug("Token revocation non-fatal error: %s", exc)

    async def is_token_revoked(self, redis: Redis | None, token: str, payload: dict[str, Any] | None = None) -> bool:
        """Check if token or user session is blacklisted in Redis."""
        if not redis:
            return False
        try:
            claims = payload or decode_token(token)
            jti = claims.get("jti")
            if jti and await redis.exists(f"auth:blacklist:{jti}"):
                return True

            user_id = claims.get("sub")
            iat = claims.get("iat")
            if user_id and iat:
                revoked_before_raw = await redis.get(f"auth:user_revoked_before:{user_id}")
                if revoked_before_raw and float(iat) < float(revoked_before_raw):
                    return True
        except Exception as exc:
            logger.debug("Token blacklist check error: %s", exc)
        return False

    async def revoke_all_user_sessions(self, redis: Redis | None, user_id: str) -> None:
        """Invalidate all active tokens and sessions issued for a user."""
        if not redis:
            return
        try:
            now_ts = datetime.now(UTC).timestamp()
            await redis.setex(f"auth:user_revoked_before:{user_id}", 604800, str(now_ts))
            logger.info("all_user_sessions_revoked", user_id=user_id, timestamp=now_ts)
        except Exception as exc:
            logger.debug("Revoke all sessions error: %s", exc)

    # --- 5. Password Recovery & Account Management ---

    async def request_password_reset(
        self,
        redis: Redis | None,
        db: AsyncSession,
        email: str,
    ) -> dict[str, str]:
        """Generate single-use password reset token with email dispatch."""
        email_clean = email.strip().lower()
        stmt = select(User).where(User.email == email_clean)
        user = (await db.execute(stmt)).scalar_one_or_none()

        if user and user.status == UserStatus.ACTIVE and redis:
            token_dispatched = False
            try:
                reset_token = secrets.token_urlsafe(32)
                await redis.setex(f"auth:pwd_reset:{reset_token}", 900, str(user.id))
                await email_service.send_password_reset_email(user.email, reset_token)
                token_dispatched = True
            except Exception as exc:
                logger.warning("password_reset_dispatch_error", user_id=str(user.id), error=type(exc).__name__)

            if token_dispatched:
                await audit_service.append_event(
                    db,
                    organization_id=user.organization_id,
                    event_type="AUTH_PASSWORD_RESET_REQUESTED",
                    actor_type=ActorType.USER,
                    actor_user_id=user.id,
                    actor_display=user.email,
                    resource_type="USER",
                    resource_id=str(user.id),
                    payload={"email": user.email},
                )
                await db.commit()

        return {
            "message": (
                "If an account with that email address exists, "
                "password reset instructions have been dispatched."
            ),
        }

    async def confirm_password_reset(
        self,
        redis: Redis | None,
        db: AsyncSession,
        token: str,
        new_password: str,
        new_password_confirm: str,
    ) -> dict[str, str]:
        """Confirm password reset using single-use token and revoke prior sessions."""
        if new_password != new_password_confirm:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password and confirmation do not match",
            )
        validate_password_strength(new_password)

        if not redis:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Password reset service temporarily unavailable",
            )

        token_key = f"auth:pwd_reset:{token.strip()}"
        user_id_str = await redis.get(token_key)
        if not user_id_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid, expired, or already-used password reset token",
            )

        await redis.delete(token_key)

        user_uuid = uuid.UUID(user_id_str)
        user = await db.get(User, user_uuid)
        if not user or user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found or inactive",
            )

        user.password_hash = get_password_hash(new_password)
        await audit_service.append_event(
            db,
            organization_id=user.organization_id,
            event_type="AUTH_PASSWORD_RESET_COMPLETED",
            actor_type=ActorType.USER,
            actor_user_id=user.id,
            actor_display=user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={"email": user.email},
        )
        await db.commit()

        await self.revoke_all_user_sessions(redis, user_id_str)

        logger.info("password_reset_confirmed_successfully", user_id=user_id_str)
        return {
            "message": "Password has been reset successfully. Please sign in with your new password.",
        }

    async def change_password(
        self,
        redis: Redis | None,
        db: AsyncSession,
        user: User,
        current_password: str,
        new_password: str,
        new_password_confirm: str,
    ) -> dict[str, str]:
        """Change password for an authenticated user and invalidate other sessions."""
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect",
            )

        if new_password != new_password_confirm:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password and confirmation do not match",
            )
        validate_password_strength(new_password)

        if verify_password(new_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password cannot be identical to current password",
            )

        user.password_hash = get_password_hash(new_password)
        await audit_service.append_event(
            db,
            organization_id=user.organization_id,
            event_type="AUTH_PASSWORD_CHANGED",
            actor_type=ActorType.USER,
            actor_user_id=user.id,
            actor_display=user.email,
            resource_type="USER",
            resource_id=str(user.id),
            payload={"email": user.email},
        )
        await db.commit()

        if redis:
            await self.revoke_all_user_sessions(redis, str(user.id))

        logger.info("password_changed_by_user", user_id=str(user.id))
        return {
            "message": "Password changed successfully. Prior sessions have been invalidated.",
        }

    async def update_profile(
        self,
        db: AsyncSession,
        user: User,
        display_name: str | None,
    ) -> User:
        """Update authenticated user profile attributes."""
        if display_name is not None:
            clean_name = display_name.strip()
            if not clean_name or len(clean_name) > 255:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Display name must be between 1 and 255 characters",
                )
            user.display_name = clean_name
            await db.commit()
            await db.refresh(user)
            logger.info("user_profile_updated", user_id=str(user.id), display_name=clean_name)
        return user

    # --- 6. Admin User Management & Invitations ---

    async def create_invitation(
        self,
        db: AsyncSession,
        admin_user: User,
        email: str,
        role: Role,
    ) -> tuple[Invitation, str, EmailDeliveryResult]:
        """Generate and persist organization invitation token (ADMIN only)."""
        if admin_user.role != Role.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organization administrators can invite users",
            )

        email_clean = validate_email_format(email)

        # 1. Check if user already exists
        stmt = select(User).where(User.email == email_clean)
        existing_user = (await db.execute(stmt)).scalar_one_or_none()
        if existing_user is not None:
            if existing_user.organization_id == admin_user.organization_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A user with this email is already a member of your organization.",
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "This email is already registered to another organization. "
                        "VERIDEX single-organization model does not allow automatic account transfer. "
                        "The user must use a separate email."
                    ),
                )

        # 2. Check if active pending invitation already exists in this organization
        pend_stmt = select(Invitation).where(
            Invitation.organization_id == admin_user.organization_id,
            Invitation.email == email_clean,
            Invitation.status == InvitationStatus.PENDING,
        )
        existing_invite = (await db.execute(pend_stmt)).scalar_one_or_none()
        now = datetime.now(UTC)
        if existing_invite:
            if existing_invite.expires_at > now:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "An active invitation for this email already exists in your organization. "
                        "You can resend or revoke it."
                    ),
                )
            else:
                existing_invite.status = InvitationStatus.EXPIRED
                await db.commit()

        org = await db.get(Organization, admin_user.organization_id)
        org_name = org.name if org else "Your Organization"

        raw_token, token_hash = generate_invitation_token()
        expires_at = now + timedelta(days=settings.invitation_expire_days)

        invitation = Invitation(
            organization_id=admin_user.organization_id,
            email=email_clean,
            role=role,
            invited_by_id=admin_user.id,
            token_hash=token_hash,
            status=InvitationStatus.PENDING,
            expires_at=expires_at,
        )
        db.add(invitation)
        await db.flush()
        await audit_service.append_event(
            db,
            organization_id=admin_user.organization_id,
            event_type="INVITATION_CREATED",
            actor_type=ActorType.USER,
            actor_user_id=admin_user.id,
            actor_display=admin_user.email,
            resource_type="INVITATION",
            resource_id=str(invitation.id),
            payload={"invitee_email": email_clean, "role": role.value},
        )
        await db.commit()
        await db.refresh(invitation)

        delivery_result = await email_service.send_invitation_email(
            to_email=email_clean,
            organization_name=org_name,
            role=role.value,
            invite_token=raw_token,
            inviter_name=admin_user.display_name or admin_user.email,
        )

        logger.info(
            "user_invitation_created",
            invitation_id=str(invitation.id),
            email=email_clean,
            organization_id=str(admin_user.organization_id),
            role=role.value,
            invited_by=str(admin_user.id),
            email_delivered=delivery_result.success,
        )
        return invitation, raw_token, delivery_result

    async def list_invitations(
        self,
        db: AsyncSession,
        admin_user: User,
        status_filter: InvitationStatus | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Invitation], int]:
        """List invitations for the admin's organization with lazy expiry updates."""
        if admin_user.role != Role.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organization administrators can view invitations",
            )

        now = datetime.now(UTC)
        # Mark expired pending invitations
        exp_stmt = select(Invitation).where(
            Invitation.organization_id == admin_user.organization_id,
            Invitation.status == InvitationStatus.PENDING,
            Invitation.expires_at <= now,
        )
        expired_invites = (await db.execute(exp_stmt)).scalars().all()
        if expired_invites:
            for inv in expired_invites:
                inv.status = InvitationStatus.EXPIRED
            await db.commit()

        base_query = select(Invitation).where(Invitation.organization_id == admin_user.organization_id)
        if status_filter:
            base_query = base_query.where(Invitation.status == status_filter)

        count_stmt = select(func.count()).select_from(base_query.subquery())
        total = (await db.execute(count_stmt)).scalar() or 0

        stmt = base_query.order_by(Invitation.created_at.desc()).offset(skip).limit(limit)
        items = (await db.execute(stmt)).scalars().all()

        return list(items), total

    async def revoke_invitation(
        self,
        db: AsyncSession,
        admin_user: User,
        invitation_id: uuid.UUID,
    ) -> Invitation:
        """Revoke a pending organization invitation."""
        if admin_user.role != Role.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organization administrators can revoke invitations",
            )

        inv = await db.get(Invitation, invitation_id)
        if not inv or inv.organization_id != admin_user.organization_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found",
            )

        if inv.status != InvitationStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot revoke invitation with status {inv.status.value}",
            )

        inv.status = InvitationStatus.REVOKED
        await audit_service.append_event(
            db,
            organization_id=admin_user.organization_id,
            event_type="INVITATION_REVOKED",
            actor_type=ActorType.USER,
            actor_user_id=admin_user.id,
            actor_display=admin_user.email,
            resource_type="INVITATION",
            resource_id=str(inv.id),
            payload={"invitee_email": inv.email, "role": inv.role.value},
        )
        await db.commit()
        await db.refresh(inv)

        logger.info(
            "user_invitation_revoked",
            invitation_id=str(inv.id),
            organization_id=str(admin_user.organization_id),
            revoked_by=str(admin_user.id),
        )
        return inv

    async def resend_invitation(
        self,
        db: AsyncSession,
        admin_user: User,
        invitation_id: uuid.UUID,
    ) -> tuple[Invitation, str, EmailDeliveryResult]:
        """Resend an invitation, rotating its token and extending its expiration."""
        if admin_user.role != Role.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organization administrators can resend invitations",
            )

        inv = await db.get(Invitation, invitation_id)
        if not inv or inv.organization_id != admin_user.organization_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found",
            )

        if inv.status not in (InvitationStatus.PENDING, InvitationStatus.EXPIRED, InvitationStatus.REVOKED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot resend invitation with status {inv.status.value}",
            )

        now = datetime.now(UTC)
        raw_token, token_hash = generate_invitation_token()
        inv.token_hash = token_hash
        inv.status = InvitationStatus.PENDING
        inv.expires_at = now + timedelta(days=settings.invitation_expire_days)
        await audit_service.append_event(
            db,
            organization_id=admin_user.organization_id,
            event_type="INVITATION_RESENT",
            actor_type=ActorType.USER,
            actor_user_id=admin_user.id,
            actor_display=admin_user.email,
            resource_type="INVITATION",
            resource_id=str(inv.id),
            payload={"invitee_email": inv.email, "role": inv.role.value},
        )
        await db.commit()
        await db.refresh(inv)

        org = await db.get(Organization, admin_user.organization_id)
        org_name = org.name if org else "Your Organization"

        delivery_result = await email_service.send_invitation_email(
            to_email=inv.email,
            organization_name=org_name,
            role=inv.role.value,
            invite_token=raw_token,
            inviter_name=admin_user.display_name or admin_user.email,
        )

        logger.info(
            "user_invitation_resent",
            invitation_id=str(inv.id),
            email=inv.email,
            organization_id=str(admin_user.organization_id),
            resent_by=str(admin_user.id),
            email_delivered=delivery_result.success,
        )
        return inv, raw_token, delivery_result

    async def verify_invitation_token(
        self,
        db: AsyncSession,
        raw_token: str,
    ) -> dict[str, Any]:
        """Verify an invitation token and return safe non-sensitive metadata."""
        if not raw_token or not raw_token.strip():
            return {"valid": False, "reason": "Missing or empty invitation token."}

        token_hash = hash_invitation_token(raw_token.strip())
        stmt = select(Invitation).where(Invitation.token_hash == token_hash)
        inv = (await db.execute(stmt)).scalar_one_or_none()

        if not inv:
            return {"valid": False, "reason": "Invalid or unrecognized invitation token."}

        if inv.status == InvitationStatus.ACCEPTED:
            return {"valid": False, "reason": "This invitation has already been accepted."}

        if inv.status == InvitationStatus.REVOKED:
            return {"valid": False, "reason": "This invitation has been revoked by an administrator."}

        now = datetime.now(UTC)
        if inv.expires_at <= now or inv.status == InvitationStatus.EXPIRED:
            if inv.status != InvitationStatus.EXPIRED:
                inv.status = InvitationStatus.EXPIRED
                await db.commit()
            return {"valid": False, "reason": "This invitation has expired. Please contact your administrator."}

        org = await db.get(Organization, inv.organization_id)
        org_name = org.name if org else "Unknown Organization"

        return {
            "valid": True,
            "email": inv.email,
            "role": inv.role.value,
            "organization_name": org_name,
            "organization_id": str(inv.organization_id),
            "expires_at": inv.expires_at.isoformat(),
        }

    async def invite_user(
        self,
        redis: Redis | None,
        db: AsyncSession,
        admin_user: User,
        email: str,
        role: Role,
    ) -> dict[str, Any]:
        """Compatibility wrapper delegating to create_invitation."""
        invitation, raw_token, delivery = await self.create_invitation(db, admin_user, email, role)
        return {
            "id": str(invitation.id),
            "invitation_token": raw_token,
            "email": invitation.email,
            "role": invitation.role.value,
            "status": invitation.status.value,
            "expires_in_days": settings.invitation_expire_days,
            "email_delivered": delivery.success,
            "message": f"Invitation dispatched to {invitation.email}",
        }

    async def revoke_user_sessions_by_admin(
        self,
        redis: Redis | None,
        db: AsyncSession,
        admin_user: User,
        target_user_id: uuid.UUID,
    ) -> None:
        """Revoke all active sessions for a user within the admin's organization."""
        if admin_user.role != Role.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organization administrators can revoke user sessions",
            )
        target_user = await db.get(User, target_user_id)
        if not target_user or target_user.organization_id != admin_user.organization_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found in your organization",
            )

        await self.revoke_all_user_sessions(redis, str(target_user.id))
        await audit_service.append_event(
            db,
            organization_id=admin_user.organization_id,
            event_type="USER_SESSIONS_REVOKED",
            actor_type=ActorType.USER,
            actor_user_id=admin_user.id,
            actor_display=admin_user.email,
            resource_type="USER",
            resource_id=str(target_user.id),
            payload={"target_email": target_user.email},
        )
        await db.commit()
        logger.info(
            "admin_revoked_user_sessions",
            admin_id=str(admin_user.id),
            target_user_id=str(target_user.id),
        )


auth_service = AuthService()
