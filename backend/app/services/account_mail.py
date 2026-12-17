import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode

from fastapi import HTTPException


logger = logging.getLogger(__name__)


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
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        username = os.getenv("SMTP_USERNAME")
        password = os.getenv("SMTP_PASSWORD")
        if not 1 <= port <= 65535 or bool(username) != bool(password):
            raise ValueError("Invalid SMTP configuration")

        step = "connect"
        with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=8) as client:
            step = "starttls"
            client.starttls(context=ssl.create_default_context())
            if username and password:
                step = "authenticate"
                client.login(username, password)
            step = "send"
            client.send_message(mail)
            step = "disconnect"
    except (OSError, ValueError) as exc:
        code = exc.smtp_code if isinstance(exc, smtplib.SMTPResponseException) else None
        if isinstance(exc, smtplib.SMTPRecipientsRefused):
            code = next(iter(exc.recipients.values()), (None,))[0]
        logger.warning(
            "account_email_smtp_error step=%s error_type=%s smtp_code=%s errno=%s",
            step, type(exc).__name__, code, getattr(exc, "errno", None),
        )
        if step == "disconnect":
            return
        raise HTTPException(503, "Account email delivery is unavailable.") from exc
