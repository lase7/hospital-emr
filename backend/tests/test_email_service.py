"""Tests for the lightweight onboarding email service (``email_service``).

Covers the dry-run (no API key) path, the Resend HTTP happy path, failure
swallowing, the two HTML templates, and the fact that the onboarding router
schedules the right background tasks.
"""
import email_service


# --------------------------------------------------------------------------- #
# send_email: dry-run, success and failure paths
# --------------------------------------------------------------------------- #
def test_send_email_without_api_key_is_dry_run(monkeypatch, caplog):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    with caplog.at_level("INFO", logger="hospital.email_service"):
        sent = email_service.send_email(
            "someone@example.com", "Hello there", "<p>Hi</p>"
        )
    assert sent is False
    # The subject + recipient are logged cleanly for local development.
    assert "someone@example.com" in caplog.text
    assert "Hello there" in caplog.text


def test_send_email_posts_to_resend(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setenv("EMAIL_FROM", "MGJ Hospital <no-reply@mgj.test>")
    captured = {}

    class _Response:
        status_code = 200

        def raise_for_status(self):
            return None

    def _fake_post(url, json=None, headers=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return _Response()

    monkeypatch.setattr(email_service.httpx, "post", _fake_post)

    sent = email_service.send_email("doc@example.com", "Subject", "<p>Body</p>")

    assert sent is True
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["json"]["to"] == ["doc@example.com"]
    assert captured["json"]["subject"] == "Subject"
    assert captured["json"]["html"] == "<p>Body</p>"
    assert captured["json"]["from"] == "MGJ Hospital <no-reply@mgj.test>"
    assert captured["headers"]["Authorization"] == "Bearer test-key"


def test_send_email_swallows_transport_errors(monkeypatch, caplog):
    monkeypatch.setenv("RESEND_API_KEY", "test-key")

    def _boom(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(email_service.httpx, "post", _boom)

    with caplog.at_level("WARNING", logger="hospital.email_service"):
        # Must not raise.
        sent = email_service.send_email("doc@example.com", "Subject", "<p>Body</p>")

    assert sent is False
    assert "network down" in caplog.text


def test_email_from_defaults_when_unset(monkeypatch):
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    assert email_service._email_from() == email_service.DEFAULT_EMAIL_FROM


def test_frontend_url_defaults_when_unset(monkeypatch):
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    assert email_service._frontend_url() == email_service.DEFAULT_FRONTEND_URL


# --------------------------------------------------------------------------- #
# Templates
# --------------------------------------------------------------------------- #
def test_received_email_content(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    captured = {}
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to, subject, html: captured.update(
            to=to, subject=subject, html=html
        ),
    )

    email_service.send_onboarding_received_email("ada@example.com", "Ada Lovelace")

    assert captured["to"] == "ada@example.com"
    assert captured["subject"] == "We've received your MGJ Hospital application"
    assert "24" in captured["html"] and "48" in captured["html"]
    assert email_service.BRAND_TEAL in captured["html"]
    assert "Ada" in captured["html"]


def test_approved_email_content(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://mgj.example")
    captured = {}
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to, subject, html: captured.update(
            to=to, subject=subject, html=html
        ),
    )

    email_service.send_onboarding_approved_email(
        "ada@example.com", "Ada Lovelace", "lab_tech"
    )

    assert captured["subject"] == "Welcome to MGJ Hospital — Your account is ready"
    assert "https://mgj.example/login" in captured["html"]
    assert "Sign in to MGJ Hospital" in captured["html"]
    assert "Lab Tech" in captured["html"]
    assert email_service.BRAND_TEAL in captured["html"]


# --------------------------------------------------------------------------- #
# Router wiring: background tasks are scheduled
# --------------------------------------------------------------------------- #
def test_staff_signup_schedules_received_email(client, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "routers.onboarding.send_onboarding_received_email",
        lambda to, name: calls.append((to, name)),
    )

    response = client.post(
        "/onboarding/staff",
        json={
            "full_name": "Dr. Ada Lovelace",
            "email": "ada@hospital.local",
            "password": "secret123",
            "role": "doctor",
            "employee_id": "EMP-9001",
            "department": "Cardiology",
        },
    )
    assert response.status_code == 201, response.text
    assert calls == [("ada@hospital.local", "Dr. Ada Lovelace")]


def test_approval_schedules_approved_email(client, super_admin_headers, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "routers.onboarding.send_onboarding_approved_email",
        lambda to, name, role: calls.append((to, name, role)),
    )

    created = client.post(
        "/onboarding/staff",
        json={
            "full_name": "Dr. Ada Lovelace",
            "email": "ada@hospital.local",
            "password": "secret123",
            "role": "doctor",
            "employee_id": "EMP-9001",
            "department": "Cardiology",
        },
    ).json()

    response = client.post(
        f"/onboarding/requests/{created['user_id']}/approve",
        headers=super_admin_headers,
    )
    assert response.status_code == 200, response.text
    assert calls == [("ada@hospital.local", "Dr. Ada Lovelace", "doctor")]
