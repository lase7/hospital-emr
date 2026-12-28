"""Lightweight transactional email service for MGJ Hospital onboarding.

Sends mail through Resend's HTTP API (``https://api.resend.com/emails``) using
``httpx``. The service is deliberately forgiving so it can never take down an
API request:

* When ``RESEND_API_KEY`` is unset (local development, CI, the test suite) the
  message is simply logged to the console instead of being sent.
* Any transport or HTTP failure is caught and logged as a warning.

Configuration is read from the environment on each call:

* ``RESEND_API_KEY`` -- Resend API key. Missing => log-only "dry run" mode.
* ``EMAIL_FROM``     -- verified sender, defaults to
  ``"MGJ Hospital <onboarding@resend.dev>"``.
* ``FRONTEND_URL``   -- base URL used for call-to-action links, defaults to
  ``"https://hospital-emr-253v.vercel.app"``.
"""
import logging
import os

import httpx

logger = logging.getLogger("hospital.email_service")

RESEND_API_URL = "https://api.resend.com/emails"
DEFAULT_EMAIL_FROM = "MGJ Hospital <onboarding@resend.dev>"
DEFAULT_FRONTEND_URL = "https://hospital-emr-253v.vercel.app"

# MGJ Hospital brand palette.
BRAND_TEAL = "#226d67"
BRAND_TEAL_DARK = "#1b574f"
INK = "#0f172a"
MUTED = "#64748b"
BORDER = "#e2e8f0"
PAGE_BG = "#f1f5f9"


def _email_from() -> str:
    """Verified sender address (falls back to the Resend test sender)."""
    return os.getenv("EMAIL_FROM") or DEFAULT_EMAIL_FROM


def _frontend_url() -> str:
    """Frontend base URL, without a trailing slash."""
    return (os.getenv("FRONTEND_URL") or DEFAULT_FRONTEND_URL).rstrip("/")


def _role_label(role: str) -> str:
    """Human-friendly role label, e.g. ``lab_tech`` -> ``Lab Tech``."""
    return (role or "").replace("_", " ").title()


def _layout(heading: str, body_html: str) -> str:
    """Wrap content in a clean, warm, responsive MGJ Hospital email shell."""
    return f"""\
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{heading}</title>
  </head>
  <body style="margin:0;padding:0;background-color:{PAGE_BG};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:{INK};">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{PAGE_BG};padding:24px 12px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background-color:#ffffff;border-radius:16px;overflow:hidden;border:1px solid {BORDER};">
            <!-- Teal brand header -->
            <tr>
              <td style="background-color:{BRAND_TEAL};padding:24px 32px;">
                <p style="margin:0;font-size:18px;font-weight:700;color:#ffffff;letter-spacing:0.2px;">
                  MGJ Hospital
                </p>
                <p style="margin:4px 0 0;font-size:12px;color:#d7ece9;">
                  Electronic Medical Records
                </p>
              </td>
            </tr>
            <!-- Body -->
            <tr>
              <td style="padding:32px;">
                <h1 style="margin:0 0 16px;font-size:20px;line-height:1.3;color:{INK};">
                  {heading}
                </h1>
                {body_html}
              </td>
            </tr>
            <!-- Footer -->
            <tr>
              <td style="padding:20px 32px 28px;border-top:1px solid {BORDER};">
                <p style="margin:0;font-size:12px;line-height:1.6;color:{MUTED};">
                  This is an automated message from MGJ Hospital. Please do not
                  reply directly to this email.
                </p>
              </td>
            </tr>
          </table>
          <p style="margin:16px 0 0;font-size:11px;color:{MUTED};">
            © MGJ Hospital. All rights reserved.
          </p>
        </td>
      </tr>
    </table>
  </body>
</html>"""


def send_email(to_email: str, subject: str, html_body: str) -> bool:
    """Send one HTML email via Resend.

    Returns ``True`` when Resend accepted the message, ``False`` otherwise.
    Never raises: a missing API key or any network/HTTP error is logged and
    swallowed so the caller's request keeps working.
    """
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key:
        logger.info(
            "[email] RESEND_API_KEY not set - skipping send (dry run). to=%s subject=%r",
            to_email,
            subject,
        )
        return False

    payload = {
        "from": _email_from(),
        "to": [to_email],
        "subject": subject,
        "html": html_body,
    }

    try:
        response = httpx.post(
            RESEND_API_URL,
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=10.0,
        )
        response.raise_for_status()
        logger.info("[email] Sent %r to %s", subject, to_email)
        return True
    except Exception as exc:  # pragma: no cover - email must never break a request
        logger.warning(
            "[email] Failed to send %r to %s: %s", subject, to_email, exc
        )
        return False


def send_onboarding_received_email(to_email: str, full_name: str) -> bool:
    """Acknowledge a fresh staff onboarding application."""
    subject = "We've received your MGJ Hospital application"
    first_name = (full_name or "there").strip().split(" ")[0] or "there"
    body = f"""\
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  Hi {first_name},
</p>
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  Thank you for applying to join <strong>MGJ Hospital</strong>. We're delighted
  that you're interested in being part of our care team.
</p>
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  Your application is now <strong>under review</strong>. Our team carefully
  verifies every applicant's credentials, and this typically takes
  <strong>24&ndash;48 hours</strong>.
</p>
<p style="margin:0;font-size:15px;line-height:1.6;color:{INK};">
  You'll receive another email from us as soon as your account has been
  approved &mdash; there's nothing more you need to do for now.
</p>"""
    return send_email(to_email, subject, _layout("Application received", body))


def send_password_reset_email(to_email: str, full_name: str, reset_url: str) -> bool:
    """Send a password-reset link (short-lived) to a user who forgot their password."""
    subject = "Reset your MGJ Hospital password"
    first_name = (full_name or "there").strip().split(" ")[0] or "there"
    body = f"""\
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  Hi {first_name},
</p>
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  We received a request to reset the password for your <strong>MGJ Hospital</strong>
  account. If this was you, choose a new password using the button below.
</p>
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 24px;">
  <tr>
    <td style="border-radius:10px;background-color:{BRAND_TEAL};">
      <a href="{reset_url}"
         style="display:inline-block;padding:12px 28px;font-size:15px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:10px;">
        Reset Password
      </a>
    </td>
  </tr>
</table>
<p style="margin:0 0 16px;font-size:13px;line-height:1.6;color:{MUTED};">
  This link will expire in <strong>15 minutes</strong> and can only be used once.
  If it expires, just request a new one.
</p>
<p style="margin:0 0 16px;font-size:13px;line-height:1.6;color:{MUTED};">
  If the button doesn't work, copy and paste this link into your browser:<br />
  <a href="{reset_url}" style="color:{BRAND_TEAL};">{reset_url}</a>
</p>
<p style="margin:0;font-size:13px;line-height:1.6;color:{MUTED};">
  If you didn't request a password reset, you can safely ignore this email &mdash;
  your password won't change.
</p>"""
    return send_email(to_email, subject, _layout("Reset your password", body))


def send_onboarding_approved_email(to_email: str, full_name: str, role: str) -> bool:
    """Welcome a newly approved member of staff and link them to sign-in."""
    subject = "Welcome to MGJ Hospital — Your account is ready"
    first_name = (full_name or "there").strip().split(" ")[0] or "there"
    login_url = f"{_frontend_url()}/login"
    body = f"""\
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  Hi {first_name},
</p>
<p style="margin:0 0 16px;font-size:15px;line-height:1.6;color:{INK};">
  Great news &mdash; your onboarding has been <strong>approved</strong> and your
  MGJ Hospital account is ready to use.
</p>
<p style="margin:0 0 24px;font-size:15px;line-height:1.6;color:{INK};">
  You've been assigned the role of
  <strong style="color:{BRAND_TEAL};">{_role_label(role)}</strong>. You can now
  sign in to access the platform.
</p>
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 24px;">
  <tr>
    <td style="border-radius:10px;background-color:{BRAND_TEAL};">
      <a href="{login_url}"
         style="display:inline-block;padding:12px 28px;font-size:15px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:10px;">
        Sign in to MGJ Hospital
      </a>
    </td>
  </tr>
</table>
<p style="margin:0;font-size:13px;line-height:1.6;color:{MUTED};">
  If the button doesn't work, copy and paste this link into your browser:<br />
  <a href="{login_url}" style="color:{BRAND_TEAL};">{login_url}</a>
</p>"""
    return send_email(to_email, subject, _layout("Welcome aboard", body))
