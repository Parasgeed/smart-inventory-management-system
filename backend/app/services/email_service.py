"""Email delivery service supporting Resend API, SMTP, and non-prod dev links."""

from email.message import EmailMessage
import html
import json
import logging
import os
import smtplib
from typing import Any, Dict, Optional
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)


def _get_env() -> str:
    return os.getenv("ENV", "production").strip().lower()


def _allow_dev_auth_links() -> bool:
    return (
        _get_env() in {"development", "test"}
        and os.getenv("ALLOW_DEV_AUTH_LINKS", "false").strip().lower() == "true"
    )


def _sanitize_header(value: str) -> str:
    return (value or "").replace("\r", " ").replace("\n", " ").strip()


def _get_frontend_url() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def _get_from_address() -> str:
    return os.getenv("EMAIL_FROM", "no-reply@smartinventory.local").strip()


def _send_via_resend(
    api_key: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> Dict[str, Any]:
    safe_subject = _sanitize_header(subject)
    payload = json.dumps(
        {
            "from": _get_from_address(),
            "to": [to_email],
            "subject": safe_subject,
            "html": html_body,
            "text": text_body,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "SmartInventory/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            status_code = getattr(resp, "status", 200)
            if 200 <= status_code < 300:
                return {"sent": True, "mode": "resend"}
            logger.error("Resend email delivery returned HTTP %s.", status_code)
            return {"sent": False, "mode": "resend_error"}
    except urllib.error.HTTPError as exc:
        logger.error("Resend email delivery failed with HTTP %s.", exc.code)
        return {"sent": False, "mode": "resend_error"}
    except Exception as exc:
        logger.error("Resend email delivery failed: %s.", type(exc).__name__)
        return {"sent": False, "mode": "resend_error"}


def _send_via_smtp(
    host: str,
    port: int,
    user: str,
    password: str,
    use_tls: bool,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> Dict[str, Any]:
    msg = EmailMessage()
    msg["From"] = _get_from_address()
    msg["To"] = to_email
    msg["Subject"] = _sanitize_header(subject)
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=10) as server:
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                if use_tls:
                    server.starttls()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        return {"sent": True, "mode": "smtp"}
    except Exception as exc:
        logger.error("SMTP email delivery failed: %s.", type(exc).__name__)
        return {"sent": False, "mode": "smtp_error"}


def send_email(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    preview_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Send an email using configured provider, or return a safe dev link off-prod."""
    resend_api_key = os.getenv("RESEND_API_KEY", "").strip()
    if resend_api_key:
        return _send_via_resend(
            api_key=resend_api_key,
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    if smtp_host:
        raw_port = os.getenv("SMTP_PORT", "587").strip()
        try:
            smtp_port = int(raw_port)
        except ValueError:
            logger.warning("Invalid SMTP_PORT value; defaulting to 587.")
            smtp_port = 587
        smtp_user = os.getenv("SMTP_USER", "").strip()
        smtp_password = os.getenv("SMTP_PASSWORD", "")
        smtp_use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() == "true"
        return _send_via_smtp(
            host=smtp_host,
            port=smtp_port,
            user=smtp_user,
            password=smtp_password,
            use_tls=smtp_use_tls,
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    if _allow_dev_auth_links():
        return {
            "sent": False,
            "mode": "dev_link",
            "preview_url": preview_url,
        }

    logger.warning(
        "No email provider configured; transactional email '%s' was not sent.",
        _sanitize_header(subject),
    )
    return {"sent": False, "mode": "unconfigured"}


def send_verification_email(
    to_email: str,
    full_name: Optional[str],
    raw_token: str,
) -> Dict[str, Any]:
    """Send an email address verification link."""
    quoted_token = urllib.parse.quote(raw_token, safe="")
    url = f"{_get_frontend_url()}/verify-email?token={quoted_token}"
    display_name = html.escape(full_name or "there")
    safe_url = html.escape(url, quote=True)
    subject = "Verify your Smart Inventory email address"
    text_body = (
        f"Hi {full_name or 'there'},\n\n"
        f"Please verify your email address by visiting the link below:\n{url}\n\n"
        "This link expires in 24 hours. If you did not create an account, you can ignore this email.\n"
    )
    html_body = (
        f"<p>Hi {display_name},</p>"
        "<p>Welcome to Smart Inventory! Please verify your email address by clicking the link below:</p>"
        f'<p><a href="{safe_url}">Verify Email Address</a></p>'
        "<p>This link expires in 24 hours. If you did not create an account, you can safely ignore this email.</p>"
    )
    return send_email(to_email, subject, html_body, text_body, preview_url=url)


def send_password_reset_email(
    to_email: str,
    full_name: Optional[str],
    raw_token: str,
) -> Dict[str, Any]:
    """Send a password reset link."""
    quoted_token = urllib.parse.quote(raw_token, safe="")
    url = f"{_get_frontend_url()}/reset-password?token={quoted_token}"
    display_name = html.escape(full_name or "there")
    safe_url = html.escape(url, quote=True)
    subject = "Reset your Smart Inventory password"
    text_body = (
        f"Hi {full_name or 'there'},\n\n"
        f"We received a request to reset your password. Use the link below to set a new password:\n{url}\n\n"
        "This link expires in 1 hour. If you did not request a reset, you can safely ignore this email.\n"
    )
    html_body = (
        f"<p>Hi {display_name},</p>"
        "<p>We received a request to reset your password. Click the link below to choose a new one:</p>"
        f'<p><a href="{safe_url}">Reset Password</a></p>'
        "<p>This link expires in 1 hour. If you did not request a password reset, you can safely ignore this email.</p>"
    )
    return send_email(to_email, subject, html_body, text_body, preview_url=url)


def send_invitation_email(
    to_email: str,
    organization_name: str,
    role_name: str,
    inviter_name: Optional[str],
    raw_token: str,
) -> Dict[str, Any]:
    """Send a workspace invitation link."""
    quoted_token = urllib.parse.quote(raw_token, safe="")
    url = f"{_get_frontend_url()}/accept-invite?token={quoted_token}"
    safe_org = html.escape(organization_name)
    safe_role = html.escape(role_name)
    safe_inviter = html.escape(inviter_name or "A workspace administrator")
    safe_url = html.escape(url, quote=True)
    subject = f"You're invited to join {organization_name} on Smart Inventory"
    text_body = (
        f"{inviter_name or 'A workspace administrator'} invited you to join "
        f"{organization_name} as '{role_name}'.\n\n"
        f"Accept your invitation here:\n{url}\n\n"
        "This invitation expires in 7 days.\n"
    )
    html_body = (
        f"<p>{safe_inviter} invited you to join <strong>{safe_org}</strong> "
        f"as <strong>{safe_role}</strong>.</p>"
        f'<p><a href="{safe_url}">Accept Invitation</a></p>'
        "<p>This invitation expires in 7 days.</p>"
    )
    return send_email(to_email, subject, html_body, text_body, preview_url=url)
