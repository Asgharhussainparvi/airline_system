import json

import httpx
import pytest
from fastapi import HTTPException

from app.services.account_mail import send_account_link


@pytest.fixture
def mailtrap_env(monkeypatch):
    monkeypatch.setenv("ACCOUNT_MAIL_TRANSPORT", "mailtrap")
    monkeypatch.setenv("MAILTRAP_API_TOKEN", "test-provider-token")
    monkeypatch.setenv("MAILTRAP_FROM_EMAIL", "accounts@example.com")
    monkeypatch.setenv("MAILTRAP_REGION", "global")
    monkeypatch.setenv("PUBLIC_FRONTEND_URL", "https://preview.example.com/")


@pytest.mark.parametrize(("region", "hostname", "purpose", "subject"), [
    ("global", "send.api.mailtrap.io", "activate", "Set your AirlineAI password"),
    ("eu", "send.api.eu.mailtrap.io", "reset", "Reset your AirlineAI password"),
])
def test_account_link_uses_transactional_https(monkeypatch, mailtrap_env, region, hostname, purpose, subject):
    monkeypatch.setenv("MAILTRAP_REGION", region)

    def send(request):
        assert request.method == "POST"
        assert str(request.url) == f"https://{hostname}/api/send"
        assert request.headers["Authorization"] == "Bearer test-provider-token"
        message = json.loads(request.content)
        assert message["from"] == {"email": "accounts@example.com"}
        assert message["to"] == [{"email": "traveler@example.com"}]
        assert message["subject"] == subject
        assert "https://preview.example.com/reset-password#token=account-token%2B%2F" in message["text"]
        return httpx.Response(200, json={"success": True, "message_ids": ["message-1"]})

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        monkeypatch.setattr(httpx, "post", client.post)
        send_account_link("traveler@example.com", "account-token+/", purpose)


@pytest.mark.parametrize(("status", "payload"), [
    (401, {"errors": ["rejected-token account-token traveler@example.com"]}),
    (200, {"success": False}),
    (200, None),
    (302, None),
])
def test_mailtrap_failure_returns_generic_error(monkeypatch, mailtrap_env, caplog, status, payload):
    def send(request):
        assert request.url.host == "send.api.mailtrap.io"
        return httpx.Response(status, json=payload, headers={"Location": "https://redirect.example.com"})

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        monkeypatch.setattr(httpx, "post", client.post)
        with pytest.raises(HTTPException) as error:
            send_account_link("traveler@example.com", "account-token", "activate")
    assert error.value.status_code == 503
    assert "account_email_mailtrap_error" in caplog.text
    assert not any(secret in caplog.text for secret in ("traveler@example.com", "account-token", "test-provider-token", "rejected-token"))


def test_mailtrap_without_token_does_not_use_the_smtp_settings(monkeypatch, mailtrap_env):
    monkeypatch.delenv("MAILTRAP_API_TOKEN")
    monkeypatch.setenv("SMTP_HOST", "sandbox.smtp.mailtrap.io")
    monkeypatch.setenv("SMTP_FROM", "sandbox@example.com")
    with pytest.raises(HTTPException) as error:
        send_account_link("traveler@example.com", "account-token", "activate")
    assert error.value.status_code == 503
