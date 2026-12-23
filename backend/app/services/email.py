from __future__ import annotations

import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage

import httpx

from ..config import get_settings

logger = logging.getLogger("audiocoach.email")


def _wrap_html_email(
    *,
    heading: str,
    greeting: str,
    body_paragraphs: list[str],
    cta_label: str | None = None,
    cta_url: str | None = None,
    footnote: str | None = None,
) -> str:
    safe_heading = html.escape(heading)
    safe_greeting = html.escape(greeting)
    paragraphs_html = "".join(
        f'<p style="margin:0 0 14px;font-size:14px;line-height:1.6;color:#2A2A2A;">{html.escape(p)}</p>'
        for p in body_paragraphs
    )
    cta_html = ""
    fallback_html = ""
    if cta_label and cta_url:
        safe_url = html.escape(cta_url, quote=True)
        safe_label = html.escape(cta_label)
        cta_html = (
            f'<div style="margin:24px 0;">'
            f'<a href="{safe_url}" '
            f'style="display:inline-block;background:#141414;color:#FFFDF7;text-decoration:none;'
            f'font-size:14px;font-weight:500;padding:12px 26px;border-radius:999px;'
            f'border:1px solid #141414;">{safe_label}</a>'
            f"</div>"
        )
        fallback_html = (
            '<div style="margin-top:18px;padding:12px 14px;border-radius:14px;'
            'background:#F6F1E6;border:1px solid rgba(20,20,20,0.12);">'
            '<p style="margin:0 0 4px;font-size:11px;font-weight:600;text-transform:uppercase;'
            'letter-spacing:0.08em;color:#6E6A60;">Or copy this link</p>'
            f'<p style="margin:0;font-size:12px;word-break:break-all;color:#141414;">{safe_url}</p>'
            "</div>"
        )

    footnote_html = (
        f'<p style="margin:20px 0 0;font-size:12px;line-height:1.5;color:#6E6A60;">{html.escape(footnote)}</p>'
        if footnote
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
  <body style="margin:0;padding:0;background:#EDE6D8;font-family:Inter,Arial,sans-serif;color:#1F1F1F;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#EDE6D8;padding:32px 16px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:520px;background:#FFFDF7;border:1px solid #141414;border-radius:22px;overflow:hidden;">
            <tr>
              <td style="padding:22px 28px;border-bottom:1px solid rgba(20,20,20,0.12);background:#FFFDF7;">
                <span style="display:inline-block;width:9px;height:9px;background:#D9541E;transform:rotate(45deg);margin-right:8px;vertical-align:middle;"></span>
                <span style="font-family:'Space Grotesk',Arial,sans-serif;font-weight:700;font-size:18px;color:#141414;letter-spacing:-0.03em;vertical-align:middle;">musique<span style="color:#D9541E;">.</span></span>
              </td>
            </tr>
            <tr>
              <td style="padding:28px;">
                <h1 style="margin:0 0 14px;font-family:'Space Grotesk',Arial,sans-serif;font-size:24px;font-weight:500;letter-spacing:-0.03em;color:#141414;line-height:1.2;">{safe_heading}</h1>
                <p style="margin:0 0 12px;font-size:14px;line-height:1.6;color:#141414;font-weight:500;">{safe_greeting}</p>
                {paragraphs_html}
                {cta_html}
                {fallback_html}
                {footnote_html}
              </td>
            </tr>
            <tr>
              <td style="padding:16px 28px;background:#FBF8F1;border-top:1px solid rgba(20,20,20,0.12);font-size:11px;color:#8A8476;">
                Musique — AI-powered singing &amp; instrument coaching
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""


async def _send_via_resend(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> bool:
    settings = get_settings()
    if not settings.resend_api_key:
        logger.error("EMAIL_BACKEND=resend but RESEND_API_KEY is empty; email to %s skipped.", to_email)
        return False

    payload: dict[str, object] = {
        "from": settings.email_from,
        "to": [to_email],
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }
    if settings.email_reply_to:
        payload["reply_to"] = settings.email_reply_to

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            if resp.status_code >= 400:
                logger.error("Resend API error (%s) for %s: %s", resp.status_code, to_email, resp.text)
                return False
            return True
    except Exception:
        logger.exception("Failed to send email via Resend to %s", to_email)
        return False


def _send_via_smtp_sync(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> bool:
    settings = get_settings()
    if not settings.smtp_host:
        logger.error("EMAIL_BACKEND=smtp but SMTP_HOST is empty; email to %s skipped.", to_email)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.email_from
    msg["To"] = to_email
    if settings.email_reply_to:
        msg["Reply-To"] = settings.email_reply_to
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception:
        logger.exception("Failed to send email via SMTP to %s", to_email)
        return False


async def send_email(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> bool:
    settings = get_settings()
    backend = (settings.email_backend or "console").strip().lower()

    if backend == "resend":
        return await _send_via_resend(
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )
    if backend == "smtp":
        return await asyncio.to_thread(
            _send_via_smtp_sync,
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    logger.info("[EMAIL:console] To=%s | Subject=%s\n%s", to_email, subject, text_body)
    return True


async def send_verification_email(
    *,
    to_email: str,
    name: str,
    verify_url: str,
    expires_hours: int,
) -> bool:
    first_name = (name or "").strip().split(" ")[0] or "there"
    subject = "Verify your email for Musique"
    text_body = (
        f"Hi {first_name},\n\n"
        f"Welcome to Musique! Please verify your email address by opening the link below:\n\n"
        f"{verify_url}\n\n"
        f"This link expires in {expires_hours} hour{'s' if expires_hours != 1 else ''}.\n\n"
        f"If you didn't create a Musique account, you can safely ignore this email."
    )
    html_body = _wrap_html_email(
        heading="Verify your email",
        greeting=f"Hi {first_name},",
        body_paragraphs=[
            "Welcome to Musique. Confirm your email address to keep your account secure and receive important updates about your practice and classes.",
            f"This verification link expires in {expires_hours} hour{'s' if expires_hours != 1 else ''}.",
        ],
        cta_label="Verify email address",
        cta_url=verify_url,
        footnote="If you didn't create a Musique account, you can safely ignore this email.",
    )
    return await send_email(to_email=to_email, subject=subject, html_body=html_body, text_body=text_body)


async def send_password_reset_email(
    *,
    to_email: str,
    name: str,
    reset_url: str,
    expires_minutes: int,
) -> bool:
    first_name = (name or "").strip().split(" ")[0] or "there"
    subject = "Reset your Musique password"
    text_body = (
        f"Hi {first_name},\n\n"
        f"We received a request to reset the password for your Musique account.\n"
        f"Open the link below to choose a new password:\n\n"
        f"{reset_url}\n\n"
        f"This link expires in {expires_minutes} minutes and can only be used once.\n\n"
        f"If you didn't request a password reset, you can safely ignore this email — your password won't change."
    )
    html_body = _wrap_html_email(
        heading="Reset your password",
        greeting=f"Hi {first_name},",
        body_paragraphs=[
            "We received a request to reset the password for your Musique account. Click below to choose a new password.",
            f"This link expires in {expires_minutes} minutes and can only be used once. Resetting your password will sign out existing sessions on other devices.",
        ],
        cta_label="Choose a new password",
        cta_url=reset_url,
        footnote="If you didn't request a password reset, you can safely ignore this email — your account stays secure.",
    )
    return await send_email(to_email=to_email, subject=subject, html_body=html_body, text_body=text_body)


async def send_password_changed_notice(*, to_email: str, name: str) -> bool:
    first_name = (name or "").strip().split(" ")[0] or "there"
    subject = "Your Musique password was changed"
    text_body = (
        f"Hi {first_name},\n\n"
        f"Your Musique account password was just changed, and all previous sessions have been signed out.\n\n"
        f"If you did not make this change, please reset your password immediately or contact support."
    )
    html_body = _wrap_html_email(
        heading="Password updated",
        greeting=f"Hi {first_name},",
        body_paragraphs=[
            "Your Musique account password was just changed. For your security, all previously active sessions have been signed out.",
            "If this was you, no further action is needed.",
        ],
        footnote="If you didn't make this change, reset your password right away to protect your account.",
    )
    return await send_email(to_email=to_email, subject=subject, html_body=html_body, text_body=text_body)
