import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode

from fastapi import HTTPException


logger = logging.getLogger(__name__)


class SandboxCredentialError(ValueError):
    """A credential-format failure with a log-safe reason."""


def clean_sandbox_credential(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1].strip()
    folded = value.lower()
    if not value:
        raise SandboxCredentialError("empty")
    if "***" in value:
        raise SandboxCredentialError("masked")
    if (value.startswith("<") and value.endswith(">")) or folded in {
        "your_username", "your_password", "your_sandbox_username", "your_sandbox_password"
    }:
        raise SandboxCredentialError("placeholder")
    return value


def require_mail() -> None:
    if not all(os.getenv(key) for key in ("SMTP_HOST", "SMTP_FROM", "PUBLIC_FRONTEND_URL")):
        raise HTTPException(503, "Account email delivery is unavailable.")


def send_account_link(email: str, token: str, purpose: str) -> None:
    require_mail()
    query = urlencode({"token": token})
    base = os.environ["PUBLIC_FRONTEND_URL"].rstrip("/")
    link = f"{base}/reset-password#{query}"
    mail = EmailMessage()
    mail["From"] = os.environ["SMTP_FROM"]
    mail["To"] = email
    mail["Subject"] = "Set your AirlineAI password" if purpose == "activate" else "Reset your AirlineAI password"
    mail.set_content(f"Open this link within 30 minutes to choose a password:\n\n{link}\n\nIgnore this email if you did not request account access.")
    step = "configuration"
    auth_mechanisms: tuple[str, ...] = ()
    sandbox_region = "none"
    normalized = False
    chosen_auth = "auto"
    try:
        host = os.environ["SMTP_HOST"].strip()
        sandbox_region = {
            "sandbox.smtp.mailtrap.io": "global",
            "sandbox.smtp.eu.mailtrap.io": "eu",
        }.get(host.lower(), "none")
        step = "configure_port"
        port = int(os.getenv("SMTP_PORT", "587"))
        if not 1 <= port <= 65535:
            raise ValueError("Invalid SMTP port")
        username = os.getenv("SMTP_USERNAME")
        password = os.getenv("SMTP_PASSWORD")
        auth_method = os.getenv("SMTP_AUTH_METHOD", "")
        if sandbox_region != "none" and auth_method in {"login", "plain"}:
            step = "configure_username"
            clean_username = clean_sandbox_credential(username)
            step = "configure_password"
            clean_password = clean_sandbox_credential(password)
            normalized = (clean_username, clean_password) != (username, password)
            username, password = clean_username, clean_password
        step = "configure_credentials"
        if bool(username) != bool(password):
            raise ValueError("Invalid SMTP configuration")

        step = "connect"
        with smtplib.SMTP(host, port, timeout=8) as client:
            step = "starttls"
            client.starttls(context=ssl.create_default_context())
            if username and password:
                step = "post_tls_greeting"
                client.ehlo_or_helo_if_needed()
                auth_mechanisms = tuple(
                    method for method in client.esmtp_features.get("auth", "").upper().split()
                    if method in {"CRAM-MD5", "PLAIN", "LOGIN"}
                )
                step = "authenticate"
                if auth_method == "login" and "LOGIN" in auth_mechanisms:
                    # Use the challenge flow for relays that close a connection
                    # when the client negotiates another advertised method.
                    chosen_auth = "LOGIN"
                    client.user, client.password = username, password
                    client.auth("LOGIN", client.auth_login, initial_response_ok=False)
                elif auth_method == "plain" and "PLAIN" in auth_mechanisms:
                    chosen_auth = "PLAIN"
                    client.user, client.password = username, password
                    client.auth("PLAIN", client.auth_plain)
                else:
                    client.login(username, password)
            step = "send"
            client.send_message(mail)
            step = "disconnect"
    except (OSError, ValueError) as exc:
        code = exc.smtp_code if isinstance(exc, smtplib.SMTPResponseException) else None
        if isinstance(exc, smtplib.SMTPRecipientsRefused):
            code = next(iter(exc.recipients.values()), (None,))[0]
        logger.warning(
            "account_email_smtp_error step=%s error_type=%s smtp_code=%s errno=%s "
            "sandbox_region=%s auth_method=%s credentials_normalized=%s auth_mechanisms=%s validation=%s",
            step, type(exc).__name__, code, getattr(exc, "errno", None), sandbox_region,
            chosen_auth, normalized, ",".join(auth_mechanisms) or "none",
            str(exc) if isinstance(exc, SandboxCredentialError) else "none",
        )
        if step == "disconnect":
            return
        raise HTTPException(503, "Account email delivery is unavailable.") from exc
