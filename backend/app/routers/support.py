from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.operations import Notification, SupportRequest
from app.routers.auth import limit
from app.routers.portal import Account, CustomerId, Db
from app.security import Principal, audit, now, require

router = APIRouter(tags=["Support"])
Agent = Annotated[Principal, Depends(require("support.manage"))]


class SupportInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    subject: str = Field(min_length=1, max_length=140)
    message: str = Field(min_length=1, max_length=2000)


class SupportReply(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    response: str = Field(min_length=1, max_length=2000)


def newest(query, offset: int):
    return query.order_by(SupportRequest.created_at.desc(), SupportRequest.id).offset(offset).limit(50)


@router.get("/customer/support")
def my_requests(owner: CustomerId, principal: Account, db: Db, offset: int = Query(0, ge=0)):
    rows = db.scalars(newest(select(SupportRequest).where(SupportRequest.user_id == principal.id), offset))
    return [
        {"id": row.id, "subject": row.subject, "message": row.message, "response": row.response,
         "created_at": row.created_at, "answered_at": row.answered_at} for row in rows
    ]


@router.post("/customer/support", status_code=201)
def create_request(payload: SupportInput, request: Request, owner: CustomerId, principal: Account, db: Db):
    limit(request, db, "support-request", str(principal.id), maximum=6)
    row = SupportRequest(user_id=principal.id, **payload.model_dump())
    db.add(row)
    db.flush()
    audit(db, principal.id, "support.request_created", row.id)
    db.commit()
    return {"id": row.id}


@router.get("/admin/support")
def staff_requests(principal: Agent, db: Db, offset: int = Query(0, ge=0)):
    return list(db.scalars(newest(select(SupportRequest), offset)))


@router.post("/admin/support/{request_id}/reply", status_code=204)
def reply_to_request(request_id: UUID, payload: SupportReply, principal: Agent, db: Db):
    row = db.get(SupportRequest, request_id, with_for_update=True)
    if not row:
        raise HTTPException(404, "Support request not found.")
    if row.answered_at:
        raise HTTPException(409, "This request has already received a reply.")
    row.response = payload.response
    row.answered_by = principal.id
    row.answered_at = now()
    db.add(Notification(
        user_id=row.user_id, subject="Support replied", message="Open Help in your traveler portal to view the reply.",
    ))
    audit(db, principal.id, "support.reply_sent", row.id)
    db.commit()
