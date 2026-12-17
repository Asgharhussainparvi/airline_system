import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode

from fastapi import HTTPException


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
    try:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=8) as client:
            client.starttls(context=ssl.create_default_context())
            if username := os.getenv("SMTP_USERNAME"):
                client.login(username, os.environ["SMTP_PASSWORD"])
            client.send_message(mail)
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(503, "Account email delivery is unavailable.") from exc
