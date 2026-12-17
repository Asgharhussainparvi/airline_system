import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import BoundedSemaphore
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts import AuditLog, LoginSession, RolePermission, User, UserRole
from app.db import get_db


EMPLOYEE_ROLES = ("manager", "booking_agent", "support_agent")
BOOKING_PERMISSIONS = {"booking.read", "booking.create", "flight.search", "assistant.use"}
PERMISSIONS = BOOKING_PERMISSIONS | {
    "booking.reconcile", "booking.recover", "booking.cancel",
    "customer.read", "customer.write", "airline.read", "airline.write",
    "employee.manage", "report.read", "finance.read", "finance.write", "audit.read",
    "notification.send", "settings.read", "support.manage",
}
ROLE_DEFAULTS = {
    "admin": PERMISSIONS,
    "manager": BOOKING_PERMISSIONS | {
        "booking.reconcile", "booking.recover", "booking.cancel", "customer.read",
        "customer.write", "airline.read", "airline.write", "finance.read",
        "report.read", "notification.send", "support.manage",
    },
    "booking_agent": BOOKING_PERMISSIONS | {"customer.read", "airline.read", "booking.reconcile"},
    "support_agent": {"booking.read", "customer.read", "notification.send", "support.manage"},
    "customer": BOOKING_PERMISSIONS,
}

bearer = HTTPBearer(auto_error=False)
_password_workers = BoundedSemaphore(3)


@dataclass(frozen=True)
class Principal:
    id: UUID
    email: str
    customer_id: UUID | None
    role: str
    permissions: frozenset[str]
    session_id: UUID

    def can(self, permission: str) -> bool:
        return permission in self.permissions


def now() -> datetime:
    return datetime.now(UTC)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def random_token() -> str:
    return secrets.token_urlsafe(32)


def derive_key(password: str, salt: bytes) -> bytes:
    if not _password_workers.acquire(timeout=3):
        raise HTTPException(503, "Sign-in is busy. Try again shortly.", headers={"Retry-After": "5"})
    try:
        return hashlib.scrypt(
            password.encode(), salt=salt, n=32768, r=8, p=3,
            maxmem=64 * 1024 * 1024, dklen=32,
        )
    finally:
        _password_workers.release()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${derive_key(password, salt).hex()}"


def password_matches(password: str, stored: str | None) -> bool:
    if stored is None:
        derive_key(password, bytes(16))
        return False
    algorithm, salt, expected = stored.split("$")
    return algorithm == "scrypt" and hmac.compare_digest(
        derive_key(password, bytes.fromhex(salt)), bytes.fromhex(expected)
    )


def current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> Principal:
    if credentials is not None and len(credentials.credentials) <= 128:
        record = db.execute(
            select(User, UserRole.role, LoginSession.id)
            .join(LoginSession, LoginSession.user_id == User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(
                LoginSession.access_hash == digest(credentials.credentials),
                LoginSession.access_expires_at > now(),
                LoginSession.expires_at > now(),
                User.active.is_(True),
                User.verified_at.is_not(None),
            )
        ).one_or_none()
        if record is not None:
            user, role, session_id = record
            permissions = PERMISSIONS if role == "admin" else db.scalars(
                select(RolePermission.permission).where(RolePermission.role == role)
            )
            return Principal(user.id, user.email, user.customer_id, role, frozenset(permissions), session_id)
    raise HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})


def require(permission: str):
    def authorize(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
        if not principal.can(permission):
            raise HTTPException(403, "You do not have permission for this operation.")
        return principal

    return authorize


def audit(db: Session, actor: UUID | None, action: str, resource: UUID | None = None) -> None:
    db.add(AuditLog(actor_id=actor, action=action, resource_id=resource))


def frontend_origins() -> list[str]:
    configured = [origin.strip().rstrip("/") for origin in os.getenv("FRONTEND_ORIGIN", "").split(",")]
    if os.getenv("APP_ENV", "development") != "production":
        configured += ["http://localhost:5173", "http://127.0.0.1:5173"]
    return sorted({origin for origin in configured if origin.startswith(("http://", "https://"))})
