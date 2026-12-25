"""Unit tests for Gmail API email delivery and transactional email helpers."""

import base64
from email import message_from_bytes
import io
import json
import logging
from pathlib import Path
from unittest.mock import patch
import urllib.error
import urllib.parse

import pytest

from app.services import email_service


FAKE_CLIENT_ID = "fake-client-id-12345"
FAKE_CLIENT_SECRET = "fake-client-secret-SUPER-SECRET-98765"
FAKE_REFRESH_TOKEN = "fake-refresh-token-PRIVATE-54321"
FAKE_ACCESS_TOKEN = "fake-access-token-BEARER-00000"


class _FakeHTTPResponse:
    """Minimal context-manager mock for urllib.request.urlopen responses."""

    def __init__(self, body: bytes, status: int = 200):
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _clear_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove all email provider env vars to isolate tests from host config."""
    for key in (
        "GMAIL_CLIENT_ID",
        "GMAIL_CLIENT_SECRET",
        "GMAIL_REFRESH_TOKEN",
        "GMAIL_SENDER_USER",
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_USER",
        "SMTP_PASSWORD",
        "SMTP_USE_TLS",
    ):
        monkeypatch.delenv(key, raising=False)


def _set_gmail_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_provider_env(monkeypatch)
    monkeypatch.setenv("GMAIL_CLIENT_ID", FAKE_CLIENT_ID)
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", FAKE_CLIENT_SECRET)
    monkeypatch.setenv("GMAIL_REFRESH_TOKEN", FAKE_REFRESH_TOKEN)
    monkeypatch.setenv("EMAIL_FROM", "noreply@example.test")


def _extract_mime_parts(raw_b64url: str):
    raw_bytes = base64.urlsafe_b64decode(raw_b64url.encode("ascii"))
    msg = message_from_bytes(raw_bytes)
    assert msg.is_multipart()
    parts = {}
    for part in msg.walk():
        content_type = part.get_content_type()
        if content_type in ("text/plain", "text/html"):
            parts[content_type] = part.get_payload(decode=True).decode("utf-8")
    return msg, parts


def test_gmail_api_happy_path(monkeypatch: pytest.MonkeyPatch):
    _set_gmail_env(monkeypatch)
    captured_requests = []

    def fake_urlopen(req, timeout=10):
        captured_requests.append((req, timeout))
        if req.full_url == "https://oauth2.googleapis.com/token":
            return _FakeHTTPResponse(
                json.dumps({"access_token": FAKE_ACCESS_TOKEN}).encode("utf-8"),
                status=200,
            )
        if req.full_url == "https://gmail.googleapis.com/gmail/v1/users/me/messages/send":
            return _FakeHTTPResponse(json.dumps({"id": "msg-1"}).encode("utf-8"), status=200)
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        result = email_service.send_email(
            to_email="recipient@example.test",
            subject="Hello\r\nInjected: Header\nLine",
            html_body="<p>Hello <b>World</b></p>",
            text_body="Hello World",
        )

    assert result == {"sent": True, "mode": "gmail_api"}
    assert len(captured_requests) == 2

    # 1. Verify OAuth2 token exchange request
    token_req, token_timeout = captured_requests[0]
    assert token_timeout == 10
    assert token_req.get_method() == "POST"
    assert token_req.full_url == "https://oauth2.googleapis.com/token"
    assert token_req.get_header("Content-type") == "application/x-www-form-urlencoded"
    token_form = urllib.parse.parse_qs(token_req.data.decode("utf-8"))
    assert token_form == {
        "client_id": [FAKE_CLIENT_ID],
        "client_secret": [FAKE_CLIENT_SECRET],
        "refresh_token": [FAKE_REFRESH_TOKEN],
        "grant_type": ["refresh_token"],
    }

    # 2. Verify Gmail API send request
    send_req, send_timeout = captured_requests[1]
    assert send_timeout == 10
    assert send_req.get_method() == "POST"
    assert (
        send_req.full_url
        == "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
    )
    assert send_req.get_header("Authorization") == f"Bearer {FAKE_ACCESS_TOKEN}"
    assert send_req.get_header("Content-type") == "application/json"

    payload = json.loads(send_req.data.decode("utf-8"))
    assert isinstance(payload.get("raw"), str)
    # Confirm base64url encoding (no standard '+' or '/')
    assert "+" not in payload["raw"]
    assert "/" not in payload["raw"]

    mime_msg, parts = _extract_mime_parts(payload["raw"])
    assert mime_msg["From"] == "noreply@example.test"
    assert mime_msg["To"] == "recipient@example.test"
    assert "\r" not in mime_msg["Subject"]
    assert "\n" not in mime_msg["Subject"]
    assert mime_msg["Subject"] == "Hello  Injected: Header Line"
    assert parts["text/plain"].strip() == "Hello World"
    assert "<p>Hello <b>World</b></p>" in parts["text/html"]


def test_gmail_api_token_exchange_401_redacts_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    _set_gmail_env(monkeypatch)
    raw_error_body = (
        f"invalid_grant secret={FAKE_CLIENT_SECRET} refresh={FAKE_REFRESH_TOKEN} "
        f"access={FAKE_ACCESS_TOKEN} raw-google-error-marker"
    )

    def fake_urlopen(req, timeout=10):
        raise urllib.error.HTTPError(
            url=req.full_url,
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(raw_error_body.encode("utf-8")),
        )

    with caplog.at_level(logging.ERROR, logger=email_service.logger.name):
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            result = email_service.send_email(
                to_email="recipient@example.test",
                subject="Test",
                html_body="<p>Hi</p>",
                text_body="Hi",
            )

    assert result == {"sent": False, "mode": "gmail_api_error"}
    log_output = caplog.text
    assert "401" in log_output
    assert FAKE_CLIENT_SECRET not in log_output
    assert FAKE_REFRESH_TOKEN not in log_output
    assert FAKE_ACCESS_TOKEN not in log_output
    assert "raw-google-error-marker" not in log_output
    assert "invalid_grant" not in log_output


def test_gmail_api_send_403_redacts_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    _set_gmail_env(monkeypatch)
    raw_error_body = (
        f"insufficientPermissions secret={FAKE_CLIENT_SECRET} "
        f"refresh={FAKE_REFRESH_TOKEN} access={FAKE_ACCESS_TOKEN} "
        f"raw-send-error-marker"
    )

    def fake_urlopen(req, timeout=10):
        if req.full_url == "https://oauth2.googleapis.com/token":
            return _FakeHTTPResponse(
                json.dumps({"access_token": FAKE_ACCESS_TOKEN}).encode("utf-8"),
                status=200,
            )
        raise urllib.error.HTTPError(
            url=req.full_url,
            code=403,
            msg="Forbidden",
            hdrs=None,
            fp=io.BytesIO(raw_error_body.encode("utf-8")),
        )

    with caplog.at_level(logging.ERROR, logger=email_service.logger.name):
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            result = email_service.send_email(
                to_email="recipient@example.test",
                subject="Test",
                html_body="<p>Hi</p>",
                text_body="Hi",
            )

    assert result == {"sent": False, "mode": "gmail_api_error"}
    log_output = caplog.text
    assert "403" in log_output
    assert FAKE_CLIENT_SECRET not in log_output
    assert FAKE_REFRESH_TOKEN not in log_output
    assert FAKE_ACCESS_TOKEN not in log_output
    assert "raw-send-error-marker" not in log_output
    assert "insufficientPermissions" not in log_output


def test_missing_gmail_env_vars_fallback_dev_link(monkeypatch: pytest.MonkeyPatch):
    _clear_provider_env(monkeypatch)
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("ALLOW_DEV_AUTH_LINKS", "true")

    preview = "http://localhost:5173/verify-email?token=abc"
    result = email_service.send_email(
        to_email="dev@example.test",
        subject="Verify",
        html_body="<p>Verify</p>",
        text_body="Verify",
        preview_url=preview,
    )

    assert result == {
        "sent": False,
        "mode": "dev_link",
        "preview_url": preview,
    }


def test_missing_gmail_env_vars_production_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
):
    _clear_provider_env(monkeypatch)
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOW_DEV_AUTH_LINKS", "true")

    result = email_service.send_email(
        to_email="prod@example.test",
        subject="Verify",
        html_body="<p>Verify</p>",
        text_body="Verify",
        preview_url="http://localhost:5173/verify-email?token=abc",
    )

    assert result == {"sent": False, "mode": "unconfigured"}


def test_send_verification_email_quotes_token_and_escapes_html(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.test/")
    raw_token = "tok+en/with=special&chars?a=1#frag"
    malicious_name = '<script>alert("xss")</script>'

    with patch.object(email_service, "send_email", return_value={"sent": True, "mode": "gmail_api"}) as mock_send:
        result = email_service.send_verification_email(
            to_email="user@example.test",
            full_name=malicious_name,
            raw_token=raw_token,
        )

    assert result == {"sent": True, "mode": "gmail_api"}
    mock_send.assert_called_once()
    _, subject, html_body, _, = mock_send.call_args.args[:4]
    preview_url = mock_send.call_args.kwargs["preview_url"]

    expected_token = urllib.parse.quote(raw_token, safe="")
    expected_url = f"https://app.example.test/verify-email?token={expected_token}"
    assert preview_url == expected_url
    assert expected_url in html_body
    assert raw_token not in preview_url
    assert "<script>" not in html_body
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_body
    assert "Verify" in subject


def test_send_password_reset_email_quotes_token_and_escapes_html(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.test")
    raw_token = "rst+1/2=3&evil=1"
    malicious_name = 'Jane <img src=x onerror="alert(1)">'

    with patch.object(email_service, "send_email", return_value={"sent": True, "mode": "gmail_api"}) as mock_send:
        result = email_service.send_password_reset_email(
            to_email="user@example.test",
            full_name=malicious_name,
            raw_token=raw_token,
        )

    assert result == {"sent": True, "mode": "gmail_api"}
    mock_send.assert_called_once()
    html_body = mock_send.call_args.args[2]
    preview_url = mock_send.call_args.kwargs["preview_url"]

    expected_token = urllib.parse.quote(raw_token, safe="")
    expected_url = f"https://app.example.test/reset-password?token={expected_token}"
    assert preview_url == expected_url
    assert expected_url in html_body
    assert "<img" not in html_body
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html_body


def test_send_invitation_email_quotes_token_and_escapes_html(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.test")
    raw_token = "inv+abc/def=ghi&j=k"
    malicious_org = 'Acme <b>"Org"</b>'
    malicious_role = "Admin & <Owner>"
    malicious_inviter = '<a href="http://evil">Bob</a>'

    with patch.object(email_service, "send_email", return_value={"sent": True, "mode": "gmail_api"}) as mock_send:
        result = email_service.send_invitation_email(
            to_email="invitee@example.test",
            organization_name=malicious_org,
            role_name=malicious_role,
            inviter_name=malicious_inviter,
            raw_token=raw_token,
        )

    assert result == {"sent": True, "mode": "gmail_api"}
    mock_send.assert_called_once()
    html_body = mock_send.call_args.args[2]
    preview_url = mock_send.call_args.kwargs["preview_url"]

    expected_token = urllib.parse.quote(raw_token, safe="")
    expected_url = f"https://app.example.test/accept-invite?token={expected_token}"
    assert preview_url == expected_url
    assert expected_url in html_body
    assert "<b>" not in html_body
    assert "&lt;b&gt;&quot;Org&quot;&lt;/b&gt;" in html_body
    assert "Admin &amp; &lt;Owner&gt;" in html_body
    assert "&lt;a href=&quot;http://evil&quot;&gt;Bob&lt;/a&gt;" in html_body


def test_no_resend_api_key_references_in_backend_app():
    app_dir = Path(__file__).resolve().parents[1] / "app"
    assert app_dir.is_dir()
    matches = []
    for path in app_dir.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if "RESEND_API_KEY" in content:
                matches.append(str(path))
    assert matches == [], f"Unexpected RESEND_API_KEY references found: {matches}"
