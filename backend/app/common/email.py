"""Pluggable email service and provider abstraction for VERIDEX."""

import asyncio
import smtplib
import socket
from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from app.common.config import get_settings
from app.common.logging import get_logger

logger = get_logger("veridex.email")


@dataclass
class EmailMessage:
    """Structure representing a transactional email dispatch."""

    to: str
    subject: str
    html_body: str
    text_body: str
    metadata: dict[str, Any] | None = None


@dataclass
class EmailDeliveryResult:
    """Detailed result of an email dispatch operation."""

    success: bool
    error: str | None = None
    error_code: str | None = None

    def __bool__(self) -> bool:
        """Allow boolean evaluation (e.g. `if result: ...`)."""
        return self.success


class BaseEmailProvider(ABC):
    """Abstract base class for all email provider implementations."""

    @abstractmethod
    async def send_email(self, message: EmailMessage) -> EmailDeliveryResult:
        """Send an email message asynchronously."""
        ...


class ConsoleEmailProvider(BaseEmailProvider):
    """Development provider that logs dispatch metadata without leaking tokens or secrets."""

    async def send_email(self, message: EmailMessage) -> EmailDeliveryResult:
        # SEC: Never log verification tokens, reset tokens, or passwords to logs
        logger.info(
            "[EMAIL DISPATCH]",
            recipient=message.to,
            subject=message.subject,
        )
        return EmailDeliveryResult(success=True)


class MockEmailProvider(BaseEmailProvider):
    """In-memory test provider capturing sent emails for test assertions."""

    def __init__(self) -> None:
        self.sent_messages: list[EmailMessage] = []

    async def send_email(self, message: EmailMessage) -> EmailDeliveryResult:
        self.sent_messages.append(message)
        logger.info(
            "[MOCK EMAIL CAPTURED]",
            recipient=message.to,
            subject=message.subject,
            queue_length=len(self.sent_messages),
        )
        return EmailDeliveryResult(success=True)

    def get_sent_messages(self) -> list[EmailMessage]:
        return list(self.sent_messages)

    def get_last_message_for(self, email: str) -> EmailMessage | None:
        email_clean = email.strip().lower()
        for msg in reversed(self.sent_messages):
            if msg.to.strip().lower() == email_clean:
                return msg
        return None

    def clear(self) -> None:
        self.sent_messages.clear()


class SMTPEmailProvider(BaseEmailProvider):
    """Production provider using standard SMTP relay with STARTTLS or SSL/TLS."""

    def __init__(
        self,
        host: str,
        port: int,
        user: str = "",
        password: str = "",
        use_tls: bool = True,
        use_ssl: bool = False,
        timeout: int = 10,
        from_email: str = "noreply@veridex.internal",
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.use_tls = use_tls
        self.use_ssl = use_ssl or (port == 465)
        self.timeout = timeout
        self.from_email = from_email

    def _sync_send(self, message: EmailMessage) -> EmailDeliveryResult:
        if not self.host or not self.host.strip():
            logger.error("smtp_delivery_failed", error_code="SMTP_CONFIG_ERROR", reason="SMTP host is not configured")
            return EmailDeliveryResult(
                success=False,
                error="SMTP host is not configured",
                error_code="SMTP_CONFIG_ERROR",
            )

        mime_msg = MIMEMultipart("alternative")
        mime_msg["Subject"] = message.subject
        mime_msg["From"] = self.from_email
        mime_msg["To"] = message.to

        part1 = MIMEText(message.text_body, "plain", "utf-8")
        part2 = MIMEText(message.html_body, "html", "utf-8")
        mime_msg.attach(part1)
        mime_msg.attach(part2)

        try:
            # Determine SSL socket vs plain/STARTTLS socket
            server: smtplib.SMTP
            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)

            with server:
                if not self.use_ssl and self.use_tls:
                    server.starttls()
                if self.user and self.password:
                    server.login(self.user, self.password)
                server.sendmail(self.from_email, [message.to], mime_msg.as_string())

            logger.info("smtp_delivery_success", recipient=message.to, subject=message.subject)
            return EmailDeliveryResult(success=True)

        except smtplib.SMTPAuthenticationError as exc:
            code = getattr(exc, "smtp_code", 535)
            safe_err = (
                f"SMTP authentication failed (code {code}): Check SMTP username and password. "
                "For Gmail, a 16-character Google App Password is required."
            )
            # SEC: Never log passwords or raw auth tokens
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type="SMTPAuthenticationError",
                error_code="SMTP_AUTH_FAILED",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_AUTH_FAILED")

        except (smtplib.SMTPConnectError, ConnectionRefusedError, socket.gaierror, OSError):
            safe_err = f"Could not connect to SMTP server at {self.host}:{self.port}"
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type="SMTPConnectError",
                error_code="SMTP_CONNECT_FAILED",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_CONNECT_FAILED")

        except smtplib.SMTPServerDisconnected:
            safe_err = (
                f"SMTP server at {self.host}:{self.port} disconnected unexpectedly "
                "(verify port and SSL/TLS mode)"
            )
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type="SMTPServerDisconnected",
                error_code="SMTP_DISCONNECTED",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_DISCONNECTED")

        except smtplib.SMTPSenderRefused:
            safe_err = f"SMTP server rejected sender identity: {self.from_email}"
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type="SMTPSenderRefused",
                error_code="SMTP_SENDER_REFUSED",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_SENDER_REFUSED")

        except smtplib.SMTPRecipientsRefused:
            safe_err = f"SMTP server rejected recipient address: {message.to}"
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type="SMTPRecipientsRefused",
                error_code="SMTP_RECIPIENT_REFUSED",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_RECIPIENT_REFUSED")

        except TimeoutError:
            safe_err = f"SMTP connection timed out after {self.timeout}s to {self.host}:{self.port}"
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type="TimeoutError",
                error_code="SMTP_TIMEOUT",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_TIMEOUT")

        except Exception as exc:
            safe_err = "SMTP delivery failed due to an unexpected error"
            logger.error(
                "smtp_delivery_failed",
                recipient=message.to,
                error_type=type(exc).__name__,
                error_code="SMTP_UNKNOWN_ERROR",
            )
            return EmailDeliveryResult(success=False, error=safe_err, error_code="SMTP_UNKNOWN_ERROR")

    async def send_email(self, message: EmailMessage) -> EmailDeliveryResult:
        return await asyncio.to_thread(self._sync_send, message)


class EmailService:
    """High-level transactional email service with domain-specific templates."""

    def __init__(self) -> None:
        self._provider: BaseEmailProvider | None = None

    def get_provider(self) -> BaseEmailProvider:
        if self._provider is None:
            settings = get_settings()
            if settings.email_provider == "mock":
                self._provider = MockEmailProvider()
            elif settings.email_provider == "smtp":
                self._provider = SMTPEmailProvider(
                    host=settings.smtp_host,
                    port=settings.smtp_port,
                    user=settings.smtp_user,
                    password=settings.smtp_password,
                    use_tls=settings.smtp_tls,
                    use_ssl=settings.smtp_ssl,
                    timeout=settings.smtp_timeout_seconds,
                    from_email=settings.email_from,
                )
            else:
                self._provider = ConsoleEmailProvider()
        return self._provider

    def set_provider(self, provider: BaseEmailProvider) -> None:
        """Override provider (e.g. for testing with MockEmailProvider)."""
        self._provider = provider

    async def send_verification_email(
        self,
        to_email: str,
        display_name: str,
        verification_token: str,
    ) -> EmailDeliveryResult:
        settings = get_settings()
        verify_url = f"{settings.frontend_base_url}/verify-email?token={verification_token}"
        subject = "VERIDEX — Verify your email address"

        text_body = (
            f"Hello {display_name},\n\n"
            f"Welcome to VERIDEX Enterprise AI Agent Governance.\n"
            f"Please verify your email address by opening the following link:\n\n"
            f"{verify_url}\n\n"
            f"This link will expire in {settings.email_verification_expire_hours} hours.\n"
            f"If you did not create a VERIDEX account, please ignore this email."
        )

        html_body = (
            '<div style="font-family: sans-serif; max-width: 600px; padding: 24px; background: #0f172a; color: #fff;">'
            '<h2 style="color: #6366f1;">VERIDEX AI Agent Governance</h2>'
            f"<p>Hello <strong>{display_name}</strong>,</p>"
            "<p>Please verify your email address to activate your account.</p>"
            '<div style="margin: 24px 0;">'
            f'<a href="{verify_url}" style="background: #4f46e5; color: #fff; padding: 12px 24px; '
            'text-decoration: none; border-radius: 8px; font-weight: 600;">Verify Email Address</a>'
            "</div>"
            f"<p style=\"color: #94a3b8; font-size: 12px;\">Direct URL: {verify_url}</p>"
            "</div>"
        )

        msg = EmailMessage(
            to=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            metadata={"type": "email_verification", "token": verification_token},
        )
        return await self.get_provider().send_email(msg)

    async def send_password_reset_email(
        self,
        to_email: str,
        reset_token: str,
    ) -> EmailDeliveryResult:
        settings = get_settings()
        reset_url = f"{settings.frontend_base_url}/reset-password?token={reset_token}"
        subject = "VERIDEX — Password Reset Request"

        text_body = (
            f"Hello,\n\n"
            f"We received a request to reset your password for your VERIDEX account.\n"
            f"Open the following link to choose a new password:\n\n"
            f"{reset_url}\n\n"
            f"This link will expire in 15 minutes.\n"
            f"If you did not request a password reset, you can safely ignore this email."
        )

        html_body = (
            '<div style="font-family: sans-serif; max-width: 600px; padding: 24px; background: #0f172a; color: #fff;">'
            '<h2 style="color: #6366f1;">VERIDEX Password Reset</h2>'
            "<p>We received a request to reset your password.</p>"
            '<div style="margin: 24px 0;">'
            f'<a href="{reset_url}" style="background: #4f46e5; color: #fff; padding: 12px 24px; '
            'text-decoration: none; border-radius: 8px; font-weight: 600;">Reset Password</a>'
            "</div>"
            f"<p style=\"color: #94a3b8; font-size: 12px;\">Direct URL: {reset_url}</p>"
            "</div>"
        )

        msg = EmailMessage(
            to=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            metadata={"type": "password_reset", "token": reset_token},
        )
        return await self.get_provider().send_email(msg)

    async def send_invitation_email(
        self,
        to_email: str,
        organization_name: str,
        role: str,
        invite_token: str,
        inviter_name: str,
    ) -> EmailDeliveryResult:
        settings = get_settings()
        invite_url = f"{settings.frontend_base_url}/register?invite={invite_token}&email={to_email}"
        subject = f"VERIDEX — Invitation to join {organization_name}"

        text_body = (
            f"Hello,\n\n"
            f"{inviter_name} has invited you to join '{organization_name}' on VERIDEX "
            f"with the role '{role}'.\n\n"
            f"Click the link below to accept the invitation and set up your account:\n\n"
            f"{invite_url}\n\n"
            f"This invitation will expire in {settings.invitation_expire_days} days.\n"
        )

        html_body = (
            '<div style="font-family: sans-serif; max-width: 600px; padding: 24px; background: #0f172a; color: #fff;">'
            '<h2 style="color: #6366f1;">VERIDEX Team Invitation</h2>'
            f"<p><strong>{inviter_name}</strong> invited you to join "
            f"<strong>{organization_name}</strong> as {role}.</p>"
            '<div style="margin: 24px 0;">'
            f'<a href="{invite_url}" style="background: #4f46e5; color: #fff; padding: 12px 24px; '
            'text-decoration: none; border-radius: 8px; font-weight: 600;">Accept Invitation</a>'
            "</div>"
            f"<p style=\"color: #94a3b8; font-size: 12px;\">Direct URL: {invite_url}</p>"
            "</div>"
        )

        msg = EmailMessage(
            to=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            metadata={"type": "organization_invitation", "token": invite_token, "role": role},
        )
        return await self.get_provider().send_email(msg)


email_service = EmailService()
