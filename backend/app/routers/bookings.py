import hashlib
import json
from datetime import UTC, date, datetime, time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import false, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import Booking, Customer, Passenger
from app.schemas import BookingCreate, BookingRead
from app.security import Principal, audit, require
from app.services.booking_events import record_hold
from app.services.duffel import DuffelClient
from decimal import Decimal, InvalidOperation

router = APIRouter(prefix="/bookings", tags=["Bookings"])

def booking_scope(principal: Principal):
    query = select(Booking)
    if principal.role == "customer":
        query = query.where(Booking.customer_id == principal.customer_id if principal.customer_id else false())
    return query


def get_idempotent_replay(
    db: Session,
    idempotency_key: str,
    request_fingerprint: str,
    principal: Principal,
) -> Booking | None:
    existing = db.scalar(
        booking_scope(principal)
        .where(Booking.idempotency_key == idempotency_key)
        .options(selectinload(Booking.passengers))
    )

    if existing is None:
        return None

    if existing.request_fingerprint != request_fingerprint:
        raise HTTPException(
            status_code=409,
            detail="Idempotency-Key was already used with a different request.",
        )

    recovery_state = (
        existing.provider_payload.get("recovery_state")
        if isinstance(existing.provider_payload, dict)
        else None
    )

    if recovery_state == "completed":
        return existing
    if recovery_state == "creation_rejected":
        raise HTTPException(422, existing.provider_payload["rejection_detail"])

    raise HTTPException(
        status_code=409,
        detail=(
            "A booking with this Idempotency-Key already exists "
            "and its creation is not confirmed. Do not create another order. "
            f"Local booking ID: {existing.id}. "
            f"Use POST /bookings/{existing.id}/recover when eligible."
        ),
    )

@router.post("", response_model=BookingRead, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    response: Response,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("booking.create")),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
    ),
) -> Booking:

    if principal.role == "customer":
        if principal.customer_id is None or payload.customer_id not in (None, principal.customer_id):
            raise HTTPException(404, "Customer not found.")
        if not idempotency_key or not idempotency_key.strip():
            raise HTTPException(422, "Idempotency-Key is required.")
        payload = payload.model_copy(update={"customer_id": principal.customer_id})
        idempotency_key = "customer:" + hashlib.sha256(
            f"{principal.customer_id}:{idempotency_key.strip()}".encode()
        ).hexdigest()

    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()

        if not idempotency_key:
            raise HTTPException(
                status_code=422,
                detail="Idempotency-Key cannot be empty.",
            )

        fingerprint_data = payload.model_dump(mode="json")
        fingerprint_json = json.dumps(
            fingerprint_data,
            sort_keys=True,
            separators=(",", ":"),
        )
        request_fingerprint = hashlib.sha256(
            fingerprint_json.encode("utf-8")
        ).hexdigest()

        existing = get_idempotent_replay(
            db,
            idempotency_key,
            request_fingerprint,
            principal,
        )

        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return existing

    if payload.customer_id is not None and db.get(
        Customer, payload.customer_id
    ) is None:
        raise HTTPException(
            status_code=404,
            detail="Customer not found.",
        )

    passenger_payload = [
        item.model_dump(
            mode="json",
            exclude={"provider_passenger_id"},
        ) | {"id": item.provider_passenger_id}
        for item in payload.passengers
    ]

    booking = Booking(
        customer_id=payload.customer_id,
        provider="duffel_test",
        provider_reference=None,
        offer_id=payload.offer_id,
        idempotency_key=idempotency_key,
        request_fingerprint=(
            request_fingerprint if idempotency_key is not None else None
        ),
        status="created",
        currency=None,
        total_amount=None,
        live_mode=False,
        provider_payload={"recovery_state": "creation_pending"},
    )

    booking.passengers = [
        Passenger(
            provider_passenger_id=item.provider_passenger_id,
            given_name=item.given_name,
            family_name=item.family_name,
            born_on=item.born_on,
            title=item.title,
            gender=item.gender,
            email=str(item.email),
            phone_number=item.phone_number,
        )
        for item in payload.passengers
    ]

    db.add(booking)

    try:
        db.flush()
        audit(db, principal.id, "booking.intent_created", booking.id)
        db.commit()

    except IntegrityError:
        db.rollback()

        if idempotency_key is not None:
            existing = get_idempotent_replay(
                db,
                idempotency_key,
                request_fingerprint,
                principal,
            )

            if existing is not None:
                response.status_code = status.HTTP_200_OK
                return existing

        raise

    try:
        order = DuffelClient().create_order(
            payload.offer_id,
            passenger_payload,
            metadata={"local_booking_id": str(booking.id)},
        )

    except Exception as exc:
        db.rollback()

        saved_booking = db.get(Booking, booking.id)

        if isinstance(exc, HTTPException) and exc.status_code == 422:
            if saved_booking is not None:
                saved_booking.status = "failed"
                saved_booking.provider_payload = {
                    "recovery_state": "creation_rejected",
                    "rejection_detail": exc.detail,
                }
                db.commit()
            raise

        if saved_booking is not None:
            saved_booking.provider_payload = {
                "recovery_state": "creation_outcome_unknown",
            }
            db.commit()

        raise HTTPException(
            status_code=502,
            detail=(
                "Duffel order creation outcome is unknown. "
                "Do not retry this booking. "
                f"Local booking ID: {booking.id}"
            ),
        ) from exc

    order_id = order.get("id") if isinstance(order, dict) else None

    if not isinstance(order_id, str) or not order_id.strip():
        booking.provider_payload = {
            "recovery_state": "creation_outcome_unknown",
        }
        db.commit()

        raise HTTPException(
            status_code=502,
            detail=(
                "Duffel did not return a valid order ID. "
                "Do not retry this booking. "
                f"Local booking ID: {booking.id}"
            ),
        )

    booking.provider_reference = order.get("booking_reference") or order_id
    booking.currency = order.get("total_currency")
    booking.total_amount = order.get("total_amount")
    booking.live_mode = bool(order.get("live_mode", False))
    booking.provider_payload = {
        **order,
        "recovery_state": "completed",
    }

    try:
        record_hold(db, principal, booking)
        db.commit()
        db.refresh(booking)

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=502,
            detail=(
                "Duffel order may have been created, but saving its details "
                "failed. Do not retry this booking. "
                f"Local booking ID: {booking.id}"
            ),
        ) from exc

    return booking


@router.get("", response_model=list[BookingRead])
def list_bookings(
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("booking.read")),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str = Query("", max_length=100),
    booking_status: str | None = Query(None, alias="status", pattern="^(created|confirmed|failed|cancelled)$"),
    date_from: date | None = None,
    date_to: date | None = None,
    trip: Literal['upcoming', 'past'] | None = None,
) -> list[Booking]:
    statement = booking_scope(principal)
    if q:
        condition = Booking.provider_reference.icontains(q, autoescape=True)
        if principal.role != "customer":
            statement = statement.outerjoin(Customer, Booking.customer_id == Customer.id)
            condition = or_(condition, Customer.display_name.icontains(q, autoescape=True))
        statement = statement.where(condition)
    if booking_status:
        statement = statement.where(Booking.status == booking_status)
    if date_from:
        statement = statement.where(Booking.created_at >= datetime.combine(date_from, time.min, UTC))
    if date_to:
        statement = statement.where(Booking.created_at <= datetime.combine(date_to, time.max, UTC))
    ordering = Booking.created_at.desc()
    if trip == "upcoming":
        statement = statement.where(Booking.departing_at >= datetime.now(UTC), Booking.status.in_(("created", "confirmed")))
        ordering = Booking.departing_at.asc()
    elif trip == "past":
        statement = statement.where(Booking.departing_at < datetime.now(UTC), Booking.status.in_(("created", "confirmed")))
        ordering = Booking.departing_at.desc()
    statement = statement.options(selectinload(Booking.passengers))
    return list(db.scalars(statement.order_by(ordering, Booking.id).offset(offset).limit(limit)))


@router.get("/{booking_id}", response_model=BookingRead)
def get_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("booking.read")),
) -> Booking:
    statement = booking_scope(principal).where(Booking.id == booking_id).options(selectinload(Booking.passengers))
    booking = db.scalars(statement).first()
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found.")
    return booking



@router.post("/{booking_id}/recover")
def recover_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("booking.recover")),
) -> dict:
    booking = db.get(Booking, booking_id)

    if booking is None:
        raise HTTPException(
            status_code=404,
            detail="Booking not found.",
        )

    if booking.provider != "duffel_test" or booking.live_mode:
        raise HTTPException(
            status_code=409,
            detail="Recovery is only supported for Duffel Test Mode bookings.",
        )

    provider_payload = booking.provider_payload

    if not isinstance(provider_payload, dict):
        raise HTTPException(
            status_code=409,
            detail="Booking does not contain valid recovery information.",
        )

    recovery_state = provider_payload.get("recovery_state")

    if recovery_state not in {
        "creation_pending",
        "creation_outcome_unknown",
    }:
        raise HTTPException(
            status_code=409,
            detail="Booking is not eligible for order recovery.",
        )

    try:
        orders = DuffelClient().list_orders(booking.offer_id)
    except HTTPException:
        raise

    matching_orders = [
        order
        for order in orders
        if isinstance(order, dict)
        and isinstance(order.get("metadata"), dict)
        and order["metadata"].get("local_booking_id") == str(booking.id)
    ]

    if not matching_orders:
        return {
            "recovery_status": "not_found",
            "booking_id": str(booking.id),
            "message": (
                "No matching Duffel order was found. "
                "The creation outcome remains unresolved. "
                "Do not create another order automatically."
            ),
        }

    if len(matching_orders) > 1:
        return {
            "recovery_status": "ambiguous",
            "booking_id": str(booking.id),
            "matching_orders": len(matching_orders),
            "message": (
                "Multiple Duffel orders match this booking. "
                "Manual investigation is required."
            ),
        }

    order = matching_orders[0]
    order_id = order.get("id")
    amount_value = order.get("total_amount")
    currency_value = order.get("total_currency")

    try:
        amount = Decimal(amount_value) if isinstance(amount_value, str) else None
    except InvalidOperation:
        amount = None

    valid_amount = (
        amount is not None
        and amount.is_finite()
        and amount > 0
    )

    valid_currency = (
        isinstance(currency_value, str)
        and len(currency_value) == 3
        and currency_value.isascii()
        and currency_value.isalpha()
        and currency_value.isupper()
    )

    if (
        not isinstance(order_id, str)
        or not order_id.strip()
        or order.get("offer_id") != booking.offer_id
        or order.get("type") != "hold"
        or order.get("live_mode") is not False
        or not valid_amount
        or not valid_currency
    ):
        return {
            "recovery_status": "invalid_match",
            "booking_id": str(booking.id),
            "message": (
                "The matching provider record is incomplete or "
                "does not match the expected Test Mode hold order."
            ),
        }
    if (
        not isinstance(order_id, str)
        or not order_id.strip()
        or order.get("type") != "hold"
        or order.get("live_mode") is not False
    ):
        return {
            "recovery_status": "invalid_match",
            "booking_id": str(booking.id),
            "message": (
                "The matching provider record is incomplete or "
                "does not match the expected Test Mode hold order."
            ),
        }

    booking.provider_reference = order.get("booking_reference") or order_id
    booking.currency = order.get("total_currency")
    booking.total_amount = order.get("total_amount")
    booking.live_mode = False
    booking.provider_payload = {
        **order,
        "recovery_state": "completed",
    }

    try:
        record_hold(db, principal, booking, recovered=True)
        db.commit()
        db.refresh(booking)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=(
                "The Duffel order was found, but saving the recovered "
                "booking failed. Do not create another order. "
                f"Local booking ID: {booking.id}"
            ),
        ) from exc

    return {
        "recovery_status": "recovered",
        "booking_id": str(booking.id),
        "provider_order_id": order_id,
        "booking": BookingRead.model_validate(booking).model_dump(mode="json"),
        "message": "The existing Duffel order was successfully recovered.",
    }


@router.get("/{booking_id}/reconcile", dependencies=[Depends(require("booking.reconcile"))])
def reconcile_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    from app.services.reconciliation import reconcile_booking_data

    booking = db.get(Booking, booking_id)

    if booking is None:
        raise HTTPException(
            status_code=404,
            detail="Booking not found.",
        )

    if booking.provider != "duffel_test":
        raise HTTPException(
            status_code=409,
            detail="Reconciliation is only supported for Duffel Test Mode bookings.",
        )

    if booking.live_mode:
        raise HTTPException(
            status_code=409,
            detail="Live bookings cannot be reconciled through this demo endpoint.",
        )

    provider_payload = booking.provider_payload

    if not isinstance(provider_payload, dict):
        raise HTTPException(
            status_code=409,
            detail="Local booking does not contain a valid provider order record.",
        )

    order_id = provider_payload.get("id")

    if not isinstance(order_id, str) or not order_id.strip():
        raise HTTPException(
            status_code=409,
            detail="Local booking does not contain a valid Duffel order ID.",
        )

    try:
        provider_order = DuffelClient().get_order(order_id)
    except HTTPException as exc:
        if exc.status_code == 404:
            return {
                "reconciliation_status": "provider_not_found",
                "booking_id": str(booking.id),
                "provider_order_id": order_id,
                "mismatches": [],
                "message": "The local booking exists, but its Duffel order was not found.",
                "read_only": True,
            }
        raise

    return reconcile_booking_data(booking, provider_order)
