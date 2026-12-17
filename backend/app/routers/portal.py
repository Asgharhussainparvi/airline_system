from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts import User
from app.db import get_db
from app.models import Booking, Customer
from app.operations import Notification, PassengerProfile
from app.schemas import CustomerRead
from app.security import Principal, audit, current_principal, now, require

router = APIRouter(tags=["Customer portal"])
Db = Annotated[Session, Depends(get_db)]
Account = Annotated[Principal, Depends(current_principal)]


def customer_id(principal: Account) -> UUID:
    if principal.role != "customer" or principal.customer_id is None:
        raise HTTPException(403, "A customer account is required.")
    return principal.customer_id


CustomerId = Annotated[UUID, Depends(customer_id)]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    display_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(None, max_length=40)


class Traveler(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    given_name: str = Field(min_length=1, max_length=100)
    family_name: str = Field(min_length=1, max_length=100)
    born_on: date


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    customer_id: UUID
    subject: str = Field(min_length=1, max_length=140)
    message: str = Field(min_length=1, max_length=1000)


@router.get("/customer/dashboard")
def dashboard(owner: CustomerId, principal: Account, db: Db):
    rows = db.execute(select(Booking.status, func.count()).where(Booking.customer_id == owner)
                      .group_by(Booking.status))
    statuses = dict(rows.all())
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == principal.id, Notification.read_at.is_(None)))
    return {"total_bookings": sum(statuses.values()), "statuses": statuses, "unread_notifications": unread}


@router.get("/customer/profile", response_model=CustomerRead)
def get_profile(owner: CustomerId, principal: Account, db: Db):
    return CustomerRead.model_validate(db.get(Customer, owner)).model_copy(update={"email": principal.email})


@router.patch("/customer/profile", response_model=CustomerRead)
def update_profile(payload: ProfileUpdate, owner: CustomerId, principal: Account, db: Db):
    profile = db.get(Customer, owner)
    profile.display_name = payload.display_name
    profile.phone = payload.phone
    audit(db, principal.id, "profile.updated", owner)
    db.commit()
    return CustomerRead.model_validate(profile).model_copy(update={"email": principal.email})


@router.get("/customer/passengers")
def passengers(owner: CustomerId, db: Db, offset: int = Query(0, ge=0)):
    return list(db.scalars(select(PassengerProfile).where(PassengerProfile.customer_id == owner)
                           .order_by(PassengerProfile.created_at.desc(), PassengerProfile.id)
                           .offset(offset).limit(50)))


@router.post("/customer/passengers", status_code=201)
def save_passenger(payload: Traveler, owner: CustomerId, db: Db):
    if payload.born_on > now().date():
        raise HTTPException(422, "Date of birth cannot be in the future.")
    passenger = PassengerProfile(customer_id=owner, **payload.model_dump())
    db.add(passenger)
    db.commit()
    db.refresh(passenger)
    return passenger


@router.delete("/customer/passengers/{passenger_id}", status_code=204)
def delete_passenger(passenger_id: UUID, owner: CustomerId, db: Db):
    passenger = db.scalar(select(PassengerProfile).where(
        PassengerProfile.id == passenger_id, PassengerProfile.customer_id == owner,
    ))
    if passenger is None:
        raise HTTPException(404, "Passenger profile not found.")
    db.delete(passenger)
    db.commit()


@router.get("/customer/notifications")
def notifications(owner: CustomerId, principal: Account, db: Db, offset: int = Query(0, ge=0)):
    return list(db.scalars(select(Notification).where(Notification.user_id == principal.id)
                           .order_by(Notification.created_at.desc(), Notification.id)
                           .offset(offset).limit(50)))


@router.post("/customer/notifications/{notification_id}/read", status_code=204)
def read_notification(notification_id: UUID, owner: CustomerId, principal: Account, db: Db):
    notification = db.scalar(select(Notification).where(
        Notification.id == notification_id, Notification.user_id == principal.id))
    if notification is None:
        raise HTTPException(404, "Notification not found.")
    notification.read_at = notification.read_at or now()
    db.commit()


@router.post("/admin/notifications", status_code=201)
def send_notification(
    payload: Message, principal: Annotated[Principal, Depends(require("notification.send"))], db: Db,
):
    customer = db.scalar(select(User).where(
        User.customer_id == payload.customer_id, User.active.is_(True), User.verified_at.is_not(None),
    ))
    if customer is None:
        raise HTTPException(404, "No active account is linked to this customer.")
    notification = Notification(user_id=customer.id, subject=payload.subject, message=payload.message)
    db.add(notification)
    db.flush()
    audit(db, principal.id, "notification.sent", notification.id)
    db.commit()
    return {"id": notification.id}
