from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.accounts import AuditLog, LoginSession, RolePermission, User, UserRole
from app.db import get_db
from app.routers.auth import account_token
from app.security import EMPLOYEE_ROLES, PERMISSIONS, Principal, audit, require
from app.services.account_mail import require_mail, send_account_link

router = APIRouter(prefix="/admin", tags=["Employee administration"])
Db = Annotated[Session, Depends(get_db)]
Administrator = Annotated[Principal, Depends(require("employee.manage"))]
EmployeeRole = Literal["manager", "booking_agent", "support_agent"]


class Invitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    role: EmployeeRole


class EmployeeUpdate(BaseModel):
    role: EmployeeRole
    active: bool


class PermissionUpdate(BaseModel):
    permissions: set[str] = Field(max_length=len(PERMISSIONS))


def employee_output(user: User, role: str) -> dict:
    return {"id": user.id, "email": user.email, "role": role, "active": user.active,
            "verified": user.verified_at is not None, "created_at": user.created_at}


@router.get("/employees")
def employees(principal: Administrator, db: Db, offset: int = Query(0, ge=0)):
    rows = db.execute(
        select(User, UserRole.role).join(UserRole, UserRole.user_id == User.id)
        .where(UserRole.role.in_(EMPLOYEE_ROLES)).order_by(User.email).offset(offset).limit(50)
    )
    return [employee_output(user, role) for user, role in rows]


@router.post("/employees", status_code=201)
def invite_employee(payload: Invitation, principal: Administrator, db: Db):
    require_mail()
    email = str(payload.email).lower()
    user_id = db.scalar(insert(User).values(email=email)
        .on_conflict_do_nothing(index_elements=[User.email]).returning(User.id))
    if user_id is None:
        raise HTTPException(409, "An account with this email already exists.")
    db.add(UserRole(user_id=user_id, role=payload.role))
    user = db.get(User, user_id)
    token = account_token(db, user, "activate")
    audit(db, principal.id, "employee.invited", user.id)
    db.commit()
    send_account_link(user.email, token, "activate")
    return employee_output(user, payload.role)


def find_employee(db: Session, user_id: UUID):
    result = db.execute(
        select(User, UserRole).join(UserRole, UserRole.user_id == User.id)
        .where(User.id == user_id, UserRole.role.in_(EMPLOYEE_ROLES)).with_for_update(of=User)
    ).one_or_none()
    if result is None:
        raise HTTPException(404, "Employee not found.")
    return result


@router.post("/employees/{user_id}/invite", status_code=204)
def resend_invite(user_id: UUID, principal: Administrator, db: Db):
    require_mail()
    user, _ = find_employee(db, user_id)
    if not user.active or user.verified_at:
        raise HTTPException(409, "Only active employees awaiting activation can be invited.")
    token = account_token(db, user, "activate")
    audit(db, principal.id, "employee.invite_resent", user.id)
    db.commit()
    send_account_link(user.email, token, "activate")


@router.patch("/employees/{user_id}")
def update_employee(user_id: UUID, payload: EmployeeUpdate, principal: Administrator, db: Db):
    user, assignment = find_employee(db, user_id)
    assignment.role = payload.role
    user.active = payload.active
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    audit(db, principal.id, f"employee.updated.{payload.role}.{'active' if payload.active else 'inactive'}", user.id)
    db.commit()
    return employee_output(user, assignment.role)


@router.get("/roles")
def roles(principal: Administrator, db: Db):
    configured = {role: [] for role in EMPLOYEE_ROLES}
    rows = db.execute(select(RolePermission.role, RolePermission.permission)
        .where(RolePermission.role.in_(EMPLOYEE_ROLES)).order_by(RolePermission.permission))
    for role, permission in rows:
        configured[role].append(permission)
    return {"roles": configured, "assignable": sorted(PERMISSIONS - {"employee.manage"})}


@router.put("/roles/{role}")
def update_role(role: EmployeeRole, payload: PermissionUpdate, principal: Administrator, db: Db):
    if not payload.permissions <= PERMISSIONS - {"employee.manage"}:
        raise HTTPException(422, "One or more permissions cannot be assigned.")
    from app.accounts import Role
    db.get(Role, role, with_for_update=True)
    db.execute(delete(RolePermission).where(RolePermission.role == role))
    db.add_all(RolePermission(role=role, permission=permission) for permission in payload.permissions)
    audit(db, principal.id, f"role.permissions_updated.{role}")
    db.commit()
    return {"permissions": sorted(payload.permissions)}


@router.get("/audit")
def audit_history(
    principal: Annotated[Principal, Depends(require("audit.read"))], db: Db,
    offset: int = Query(0, ge=0), actor_id: UUID | None = None,
):
    query = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id).offset(offset).limit(50)
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    return list(db.scalars(query))
