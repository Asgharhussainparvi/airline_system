from decimal import Decimal, InvalidOperation
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.accounts import AuditLog, User
from app.db import get_db
from app.models import Booking
from app.operations import CancellationRequest, Notification, Payment, Refund
from app.routers.bookings import booking_scope
from app.routers.finance import transaction_output
from app.security import Principal, audit, now, require
from app.services.duffel import DuffelClient
from app.services.itinerary import itinerary_pdf, itinerary_segments

router = APIRouter(tags=["Booking itinerary and cancellation"])
Db = Annotated[Session, Depends(get_db)]
Reader = Annotated[Principal, Depends(require("booking.read"))]
Reviewer = Annotated[Principal, Depends(require("booking.cancel"))]
StaffReader = Annotated[Principal, Depends(require("finance.read"))]


class CancellationInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)


def read_booking(booking_id: UUID, principal: Principal, db: Session) -> Booking:
    booking = db.scalar(booking_scope(principal).where(Booking.id == booking_id)
                        .options(selectinload(Booking.passengers)))
    if booking is None:
        raise HTTPException(404, "Booking not found.")
    return booking


def get_provider_order(booking: Booking) -> dict:
    order_id = (booking.provider_payload or {}).get("id")
    if booking.provider != "duffel_test" or booking.live_mode or not order_id:
        raise HTTPException(409, "A supported provider order is required.")
    order = DuffelClient().get_order(order_id)
    if order.get("id") != order_id or order.get("live_mode") is not False:
        raise HTTPException(502, "Provider order could not be verified.")
    return order


@router.get("/bookings/{booking_id}/itinerary")
def read_itinerary(booking_id: UUID, principal: Reader, db: Db):
    booking = read_booking(booking_id, principal, db)
    return itinerary_segments(booking.provider_payload or {})


@router.get("/bookings/{booking_id}/itinerary.pdf")
def download_itinerary(booking_id: UUID, principal: Reader, db: Db):
    booking = read_booking(booking_id, principal, db)
    order = get_provider_order(booking)
    return Response(
        itinerary_pdf(booking, order), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="itinerary-{booking.id}.pdf"'},
    )


@router.get("/bookings/{booking_id}/history")
def history(booking_id: UUID, principal: Reader, db: Db):
    booking = read_booking(booking_id, principal, db)
    events = db.execute(select(AuditLog.action, AuditLog.created_at).where(
        AuditLog.resource_id == booking.id, AuditLog.action.startswith("booking."),
    ).order_by(AuditLog.created_at.desc(), AuditLog.id).limit(100))
    return [{"action": action, "created_at": created_at} for action, created_at in events]


@router.get("/bookings/{booking_id}/cancellation")
def get_cancellation(booking_id: UUID, principal: Reader, db: Db):
    booking = read_booking(booking_id, principal, db)
    row = db.get(CancellationRequest, booking.id)
    if not row:
        return None
    return {
        "status": row.status, "reason": row.reason, "created_at": row.created_at,
        "resolved_at": row.resolved_at,
    }


@router.post("/bookings/{booking_id}/cancellation", status_code=202)
def request_cancellation(booking_id: UUID, payload: CancellationInput, principal: Reader, db: Db):
    booking = read_booking(booking_id, principal, db)
    if not booking.provider_reference or booking.status in ("cancelled", "failed"):
        raise HTTPException(409, "This booking cannot be submitted for cancellation.")
    created = db.scalar(insert(CancellationRequest).values(
        booking_id=booking.id, requester_id=principal.id, reason=payload.reason,
    ).on_conflict_do_nothing(index_elements=[CancellationRequest.booking_id])
        .returning(CancellationRequest.booking_id))
    if created is None:
        raise HTTPException(409, "This booking already has a cancellation request.")
    audit(db, principal.id, "booking.cancellation_requested", booking.id)
    db.commit()
    return {"status": "requested"}


@router.get("/bookings/{booking_id}/refunds")
def booking_refunds(booking_id: UUID, principal: Reader, db: Db):
    booking = read_booking(booking_id, principal, db)
    rows = db.scalars(select(Refund).join(Payment, Payment.id == Refund.payment_id)
                     .where(Payment.booking_id == booking.id)
                     .order_by(Refund.occurred_on.desc(), Refund.id).limit(50))
    return [
        {"id": row.id, "amount": str(row.amount), "currency": row.currency,
         "status": row.status, "occurred_on": row.occurred_on}
        for row in rows
    ]


@router.get("/admin/cancellations")
def cancellations(principal: Reviewer, db: Db, offset: int = Query(0, ge=0)):
    query = select(CancellationRequest).order_by(
        CancellationRequest.created_at.desc(), CancellationRequest.booking_id
    ).offset(offset).limit(50)
    return list(db.scalars(query))


@router.post("/admin/cancellations/{booking_id}/decline", status_code=204)
def decline_cancellation(booking_id: UUID, payload: CancellationInput, principal: Reviewer, db: Db):
    booking = read_booking(booking_id, principal, db)
    request = db.get(CancellationRequest, booking.id, with_for_update=True)
    if request is None:
        raise HTTPException(404, "Cancellation request not found.")
    if request.status != "requested":
        raise HTTPException(409, "Only an open request can be declined.")
    request.status = "declined"
    request.resolved_at = now()
    audit(db, principal.id, "booking.cancellation_declined", booking.id)
    db.add(Notification(user_id=request.requester_id, subject="Cancellation request declined",
                        message=f"Booking {booking.provider_reference}: {payload.reason}"[:1000]))
    db.commit()


@router.post("/admin/cancellations/{booking_id}/sync")
def sync_cancellation(booking_id: UUID, principal: Reviewer, db: Db):
    booking = read_booking(booking_id, principal, db)
    request = db.get(CancellationRequest, booking.id)
    if request is None:
        raise HTTPException(404, "Cancellation request not found.")
    if request.status == "confirmed":
        return {"status": "confirmed"}
    order = get_provider_order(booking)
    cancellation = order.get("cancellation") or {}
    if not order.get("cancelled_at") or not cancellation.get("confirmed_at") or not cancellation.get("id"):
        raise HTTPException(409, "Duffel has not confirmed cancellation.")
    request = db.get(CancellationRequest, booking.id, with_for_update=True, populate_existing=True)
    if request.status == "confirmed":
        return {"status": "confirmed"}
    request.status = "confirmed"
    request.resolved_at = now()
    request.provider_cancellation_id = cancellation["id"]
    try:
        refund_amount = Decimal(cancellation.get("refund_amount") or "0")
    except InvalidOperation:
        raise HTTPException(502, "Provider refund amount is invalid.") from None
    if not refund_amount.is_finite() or not Decimal("0") <= refund_amount < Decimal("1000000000000"):
        raise HTTPException(502, "Provider refund amount is invalid.")
    request.provider_refund_amount = refund_amount
    request.provider_refund_currency = cancellation.get("refund_currency")
    booking.status = "cancelled"
    booking.provider_payload = {**booking.provider_payload, **order}
    audit(db, principal.id, "booking.cancellation_confirmed", booking.id)
    if booking.customer_id is not None:
        account = db.scalar(select(User).where(User.customer_id == booking.customer_id))
        if account:
            db.add(Notification(
                user_id=account.id, subject="Booking cancellation confirmed",
                message=f"Duffel confirmed cancellation for booking {booking.provider_reference}.",
            ))
    db.commit()
    return {"status": "confirmed"}


@router.get("/bookings/{booking_id}/finance")
def booking_finance(booking_id: UUID, principal: StaffReader, db: Db):
    booking = read_booking(booking_id, principal, db)
    payments = list(db.scalars(select(Payment).where(Payment.booking_id == booking.id).order_by(Payment.occurred_on)))
    refunds = list(db.scalars(select(Refund).join(Payment, Payment.id == Refund.payment_id)
                              .where(Payment.booking_id == booking.id).order_by(Refund.occurred_on)))
    collected = sum((payment.amount for payment in payments if payment.status == "settled"), Decimal("0"))
    refunded = sum((refund.amount for refund in refunds if refund.status == "settled"), Decimal("0"))
    amount = booking.booking_amount
    return {
        "currency": booking.currency, "booking_amount": str(amount) if amount is not None else None,
        "collected": str(collected), "refunded": str(refunded), "net_collected": str(collected - refunded),
        "outstanding": str(max(amount - collected, Decimal("0"))) if amount is not None else None,
        "payments": [transaction_output(row) for row in payments],
        "refunds": [transaction_output(row) for row in refunds],
    }
