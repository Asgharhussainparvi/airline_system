import os
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.accounts import AuthLimit, LoginSession, PasswordToken, User, UserRole
from app.db import get_db
from app.models import Customer
from app.security import Principal, audit, current_principal, digest, frontend_origins, hash_password, now, password_matches, random_token
from app.services.account_mail import require_mail, send_account_link

router = APIRouter(prefix="/auth", tags=["Authentication"])
Db = Annotated[Session, Depends(get_db)]
Account = Annotated[Principal, Depends(current_principal)]
NewPassword = Annotated[str, Field(min_length=12, max_length=128)]


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr


class Registration(EmailInput):
    display_name: str = Field(min_length=1, max_length=100, pattern=r"\S")


class Login(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class PasswordReset(BaseModel):
    token: str = Field(min_length=30, max_length=128)
    password: NewPassword


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    password: NewPassword


def limit(request: Request, db: Session, action: str, subject: str = "", maximum: int = 12) -> None:
    current = now()
    window = int(current.timestamp()) // 900
    ip = request.client.host if request.client else "unknown"
    limits = [(f"network:{ip}", maximum * 10)]
    if subject:
        limits.append((f"subject:{subject}", maximum))
    blocked = False
    for value, threshold in limits:
        statement = insert(AuthLimit).values(
            key=digest(f"{action}:{window}:{value}"),
            attempts=1,
            expires_at=current + timedelta(minutes=15),
        )
        attempts = db.scalar(statement.on_conflict_do_update(
            index_elements=[AuthLimit.key],
            set_={"attempts": AuthLimit.attempts + 1},
        ).returning(AuthLimit.attempts))
        blocked |= attempts > threshold
    db.commit()
    if blocked:
        raise HTTPException(429, "Too many attempts. Try again later.", headers={"Retry-After": "900"})


def check_origin(request: Request) -> None:
    if request.headers.get("origin") not in frontend_origins():
        raise HTTPException(403, "Request origin is not allowed.")


def cookie_name() -> str:
    return "__Host-airline_refresh" if os.getenv("APP_ENV") == "production" else "airline_refresh"


def issue_session(response: Response, session: LoginSession) -> dict:
    access, refresh = random_token(), random_token()
    session.access_hash = digest(access)
    session.refresh_hash = digest(refresh)
    session.access_expires_at = now() + timedelta(minutes=15)
    response.set_cookie(
        cookie_name(), refresh, path="/", httponly=True, samesite="lax",
        secure=os.getenv("APP_ENV") == "production",
        max_age=max(0, int((session.expires_at - now()).total_seconds())),
    )
    return {"access_token": access, "expires_in": 900}


def account_token(db: Session, user: User, purpose: str) -> str:
    token = random_token()
    db.add(PasswordToken(
        digest=digest(token), user_id=user.id, purpose=purpose,
        expires_at=now() + timedelta(minutes=30),
    ))
    return token


def deliver_reset_link(email: str, token: str) -> None:
    try:
        send_account_link(email, token, "reset")
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        # The mail service logs the failure without recipient or token details.


@router.post("/register", status_code=202)
def register(payload: Registration, request: Request, db: Db):
    require_mail()
    email = str(payload.email).lower()
    limit(request, db, "register", email, maximum=4)
    found = db.scalar(select(User).where(User.email == email))
    if found is None:
        customer = Customer(display_name=payload.display_name.strip(), email=email)
        db.add(customer)
        db.flush()
        user_id = db.scalar(insert(User).values(email=email, customer_id=customer.id)
            .on_conflict_do_nothing(index_elements=[User.email]).returning(User.id))
        if user_id is None:
            db.rollback()
            return {"accepted": True}
        db.add(UserRole(user_id=user_id, role="customer"))
        found = db.get(User, user_id)
    if found.active and found.customer_id and found.verified_at is None:
        token = account_token(db, found, "activate")
        db.commit()
        send_account_link(email, token, "activate")
    return {"accepted": True}


@router.post("/login", dependencies=[Depends(check_origin)])
def login(payload: Login, request: Request, response: Response, db: Db):
    email = str(payload.email).lower()
    limit(request, db, "login", email)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if not password_matches(payload.password, user.password_hash if user else None) or (
        not user.active or not user.verified_at
    ):
        raise HTTPException(401, "Email or password is incorrect, or the account is unavailable.")
    session = LoginSession(user_id=user.id, expires_at=now() + timedelta(days=14))
    result = issue_session(response, session)
    db.add(session)
    audit(db, user.id, "account.login", user.id)
    db.commit()
    return result


@router.post("/refresh", dependencies=[Depends(check_origin)])
def refresh(request: Request, response: Response, db: Db):
    token = request.cookies.get(cookie_name(), "")
    if not token or len(token) > 128:
        raise HTTPException(401, "Session expired.")
    session = db.scalar(
        select(LoginSession)
        .join(User, User.id == LoginSession.user_id)
        .where(
            LoginSession.refresh_hash == digest(token), LoginSession.expires_at > now(),
            User.active.is_(True), User.verified_at.is_not(None),
        )
        .with_for_update(of=LoginSession)
    )
    if session is None:
        raise HTTPException(401, "Session expired.")
    result = issue_session(response, session)
    db.commit()
    return result


@router.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(request: Request, response: Response, db: Db):
    token = request.cookies.get(cookie_name(), "")
    if token and len(token) <= 128:
        db.execute(delete(LoginSession).where(LoginSession.refresh_hash == digest(token)))
        db.commit()
    response.delete_cookie(
        cookie_name(), path="/", secure=os.getenv("APP_ENV") == "production",
        httponly=True, samesite="lax",
    )


@router.get("/me")
def me(principal: Account):
    return {
        "id": principal.id, "email": principal.email, "role": principal.role,
        "permissions": sorted(principal.permissions), "customer_id": principal.customer_id,
    }


@router.post("/forgot-password", status_code=202)
def forgot_password(payload: EmailInput, request: Request, db: Db, tasks: BackgroundTasks):
    require_mail()
    email = str(payload.email).lower()
    limit(request, db, "reset-request", email, maximum=4)
    user = db.scalar(select(User).where(User.email == email, User.active.is_(True)))
    if user and user.verified_at:
        token = account_token(db, user, "reset")
        db.commit()
        tasks.add_task(deliver_reset_link, email, token)
    return {"accepted": True}


@router.post("/reset-password", status_code=204)
def reset_password(payload: PasswordReset, request: Request, db: Db):
    limit(request, db, "reset-use", digest(payload.token), maximum=6)
    token_hash = digest(payload.token)
    user = db.scalar(
        select(User).join(PasswordToken, PasswordToken.user_id == User.id)
        .where(PasswordToken.digest == token_hash, User.active.is_(True))
        .with_for_update(of=User)
    )
    token = db.get(PasswordToken, token_hash)
    if user is None or token is None or token.expires_at <= now() or (
        token.purpose == "activate" and user.verified_at is not None
    ):
        raise HTTPException(400, "This account link is invalid or expired.")
    user.password_hash = hash_password(payload.password)
    user.verified_at = user.verified_at or now()
    db.execute(delete(PasswordToken).where(PasswordToken.user_id == user.id))
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    audit(db, user.id, f"account.{token.purpose}", user.id)
    db.commit()


@router.get("/sessions")
def list_sessions(principal: Account, db: Db):
    sessions = db.scalars(select(LoginSession).where(
        LoginSession.user_id == principal.id, LoginSession.expires_at > now()
    ).order_by(LoginSession.created_at.desc()).limit(100))
    return [
        {"id": session.id, "current": session.id == principal.session_id,
         "created_at": session.created_at, "expires_at": session.expires_at}
        for session in sessions
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: UUID, principal: Account, db: Db):
    if not db.execute(delete(LoginSession).where(
        LoginSession.id == session_id, LoginSession.user_id == principal.id,
    )).rowcount:
        raise HTTPException(404, "Session not found.")
    db.commit()


@router.post("/change-password", status_code=204)
def change_password(payload: PasswordChange, request: Request, principal: Account, db: Db):
    limit(request, db, "password-change", str(principal.id))
    user = db.get(User, principal.id, with_for_update=True)
    if not password_matches(payload.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    user.password_hash = hash_password(payload.password)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.execute(delete(PasswordToken).where(PasswordToken.user_id == user.id))
    audit(db, user.id, "account.password_changed", user.id)
    db.commit()
