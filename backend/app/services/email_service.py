import logging
from typing import Tuple

import httpx

from app.core.config import settings

logger = logging.getLogger("cashbuddy.email")


async def send_email(to_email: str, subject: str, html_body: str, text_body: str) -> Tuple[bool, str]:
    """Send transactional email via Resend or SendGrid.

    Returns (delivered, provider_status).
    Never claims email was delivered when credentials are missing.
    """
    provider = settings.EMAIL_PROVIDER.lower().strip()

    if provider == "resend" and settings.RESEND_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": settings.EMAIL_FROM,
                        "to": [to_email],
                        "subject": subject,
                        "html": html_body,
                        "text": text_body,
                    },
                )
            if 200 <= resp.status_code < 300:
                return True, "resend_sent"
            logger.warning("Resend delivery failed with status %s", resp.status_code)
            return False, f"resend_error_{resp.status_code}"
        except Exception as exc:
            logger.warning("Resend request error: %s", type(exc).__name__)
            return False, "resend_unavailable"

    if provider == "sendgrid" and settings.SENDGRID_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={
                        "Authorization": f"Bearer {settings.SENDGRID_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "personalizations": [{"to": [{"email": to_email}]}],
                        "from": {"email": settings.EMAIL_FROM},
                        "subject": subject,
                        "content": [
                            {"type": "text/plain", "value": text_body},
                            {"type": "text/html", "value": html_body},
                        ],
                    },
                )
            if 200 <= resp.status_code < 300:
                return True, "sendgrid_sent"
            logger.warning("SendGrid delivery failed with status %s", resp.status_code)
            return False, f"sendgrid_error_{resp.status_code}"
        except Exception as exc:
            logger.warning("SendGrid request error: %s", type(exc).__name__)
            return False, "sendgrid_unavailable"

    # Unconfigured provider: log notice without claiming delivery.
    logger.info("Email provider not configured (%s). Message queued only in dev console.", provider)
    if not settings.is_production:
        logger.info("[DEV EMAIL -> %s] Subject: %s\n%s", to_email, subject, text_body)
    return False, "provider_not_configured"


async def send_otp_email(to_email: str, full_name: str, otp_code: str) -> Tuple[bool, str]:
    subject = f"{settings.APP_NAME} – Your Verification Code"
    text_body = (
        f"Hi {full_name},\n\n"
        f"Your 6-digit CashBuddy AI verification code is: {otp_code}\n\n"
        f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes and can only be used once.\n"
        "If you did not request this, you can safely ignore this email.\n"
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;">
      <h2 style="color:#0f172a;margin:0 0 8px;">CashBuddy AI</h2>
      <p style="color:#475569;margin:0 0 20px;">Hi {full_name}, use the code below to verify your email address.</p>
      <div style="background:#f1f5f9;border-radius:10px;padding:18px;text-align:center;letter-spacing:8px;font-size:32px;font-weight:700;color:#0f172a;">
        {otp_code}
      </div>
      <p style="color:#64748b;font-size:13px;margin:20px 0 0;">
        This code expires in {settings.OTP_EXPIRE_MINUTES} minutes and is single-use. Never share it with anyone.
      </p>
    </div>
    """
    return await send_email(to_email, subject, html_body, text_body)


async def send_password_reset_email(to_email: str, full_name: str, reset_link: str) -> Tuple[bool, str]:
    subject = f"{settings.APP_NAME} – Reset Your Password"
    text_body = (
        f"Hi {full_name},\n\n"
        f"Use the link below to reset your CashBuddy AI password:\n{reset_link}\n\n"
        f"This link expires in {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes and can only be used once.\n"
        "If you did not request a password reset, please ignore this email.\n"
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;border:1px solid #e2e8f0;border-radius:12px;">
      <h2 style="color:#0f172a;margin:0 0 8px;">Reset your password</h2>
      <p style="color:#475569;margin:0 0 20px;">Hi {full_name}, click the button below to choose a new password for CashBuddy AI.</p>
      <a href="{reset_link}" style="display:inline-block;background:#0f172a;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;">
        Reset Password
      </a>
      <p style="color:#64748b;font-size:13px;margin:20px 0 0;">
        This link expires in {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes and can only be used once.
      </p>
    </div>
    """
    return await send_email(to_email, subject, html_body, text_body)
