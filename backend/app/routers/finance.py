import csv
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Booking
from app.operations import Expense, Payment, Refund
from app.security import Principal, audit, now, require

router = APIRouter(prefix="/admin/finance", tags=["Finance"])
Db = Annotated[Session, Depends(get_db)]
Writer = Annotated[Principal, Depends(require("finance.write"))]
Reader = Annotated[Principal, Depends(require("finance.read"))]
TransactionKind = Literal["payments", "refunds", "expenses"]
TransactionStatus = Literal["pending", "settled", "failed"]
MODELS = {"payments": Payment, "refunds": Refund, "expenses": Expense}


class Amount(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    currency: str = Field(pattern="^[A-Z]{3}$")
    reference: str = Field(min_length=1, max_length=120)
    occurred_on: date


class PaymentInput(Amount):
    booking_id: UUID
    status: TransactionStatus


class RefundInput(Amount):
    payment_id: UUID
    status: TransactionStatus


class ExpenseInput(Amount):
    category: str = Field(min_length=1, max_length=100)


def transaction_output(row) -> dict:
    return {column.name: (
        str(value) if isinstance(value := getattr(row, column.name), Decimal) else value
    ) for column in row.__table__.columns}


def post_transaction(db: Session, principal: Principal, row, action: str) -> dict:
    if row.occurred_on > now().date():
        raise HTTPException(422, "Transaction date cannot be in the future.")
    db.add(row)
    try:
        db.flush()
        audit(db, principal.id, action, row.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "The transaction reference already exists or its data is invalid.") from exc
    return transaction_output(row)


@router.post("/payments", status_code=201)
def payment(payload: PaymentInput, principal: Writer, db: Db):
    booking = db.get(Booking, payload.booking_id, with_for_update=True)
    if booking is None:
        raise HTTPException(404, "Booking not found.")
    if not booking.live_mode or booking.currency != payload.currency:
        raise HTTPException(409, "Payment records require a live booking in the same currency.")
    return post_transaction(db, principal, Payment(**payload.model_dump()), "finance.payment_recorded")


def validate_refund(db: Session, payment: Payment, amount: Decimal, exclude: UUID | None = None) -> None:
    existing = select(func.coalesce(func.sum(Refund.amount), 0)).where(
        Refund.payment_id == payment.id, Refund.status.in_(("pending", "settled")),
    )
    if exclude is not None:
        existing = existing.where(Refund.id != exclude)
    if db.scalar(existing) + amount > payment.amount:
        raise HTTPException(409, "Refund amount exceeds the available payment balance.")


@router.post("/refunds", status_code=201)
def refund(payload: RefundInput, principal: Writer, db: Db):
    payment = db.get(Payment, payload.payment_id, with_for_update=True)
    if payment is None:
        raise HTTPException(404, "Payment not found.")
    if payment.status != "settled" or payment.currency != payload.currency:
        raise HTTPException(409, "Refunds require a settled payment in the same currency.")
    if payload.status != "failed":
        validate_refund(db, payment, payload.amount)
    return post_transaction(db, principal, Refund(**payload.model_dump()), "finance.refund_recorded")


@router.post("/expenses", status_code=201)
def expense(payload: ExpenseInput, principal: Writer, db: Db):
    return post_transaction(db, principal, Expense(**payload.model_dump()), "finance.expense_recorded")


class Settlement(BaseModel):
    status: Literal["settled", "failed"]


@router.patch("/transactions/{kind}/{transaction_id}")
def settle(
    kind: Literal["payments", "refunds"], transaction_id: UUID,
    payload: Settlement, principal: Writer, db: Db,
):
    row = db.get(MODELS[kind], transaction_id, with_for_update=(kind == "payments"))
    if row is None:
        raise HTTPException(404, "Transaction not found.")
    if kind == "refunds":
        payment = db.get(Payment, row.payment_id, with_for_update=True)
        db.refresh(row, with_for_update=True)
        if row.status == "pending" and payload.status == "settled":
            validate_refund(db, payment, row.amount, exclude=row.id)
    if row.status != "pending":
        raise HTTPException(409, "Only pending transactions can change status.")
    row.status = payload.status
    audit(db, principal.id, f"finance.{kind}.{payload.status}", row.id)
    db.commit()
    return transaction_output(row)


def report_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    end = date_to or now().date()
    start = date_from or end - timedelta(days=30)
    if not timedelta(0) <= end - start <= timedelta(days=366):
        raise HTTPException(422, "Select a valid date range of up to 367 days.")
    return start, end


def summaries(db: Session, start: date, end: date, interval: str) -> list[dict]:
    groups = {}
    for name, model in MODELS.items():
        period = func.date_trunc(interval, model.occurred_on).label("period")
        query = select(period, model.currency, func.sum(model.amount)).where(
            model.occurred_on.between(start, end)).group_by(period, model.currency)
        if model is not Expense:
            query = query.where(model.status == "settled")
        for occurred, currency, amount in db.execute(query):
            key = (occurred.date().isoformat(), currency)
            series = groups.setdefault(key, {})
            series[name] = amount
    return [
        {
            "period": period, "currency": currency,
            "collected": str(values.get("payments", 0)), "refunded": str(values.get("refunds", 0)),
            "expenses": str(values.get("expenses", 0)),
            "net_collected": str(values.get("payments", 0) - values.get("refunds", 0)),
        }
        for (period, currency), values in sorted(groups.items())
    ]


def csv_response(columns, rows, filename: str) -> Response:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([
            "'" + item if isinstance(item, str) and item.lstrip().startswith(("=", "+", "-", "@"))
            else item for item in row
        ])
    return Response(output.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'})


@router.get("/reports")
def reports(
    principal: Reader, db: Db, date_from: date | None = None, date_to: date | None = None,
    interval: Literal["day", "month"] = "month", export: Literal["csv"] | None = None,
):
    start, end = report_period(date_from, date_to)
    rows = summaries(db, start, end, interval)
    if export:
        columns = ["period", "currency", "collected", "refunded", "expenses", "net_collected"]
        return csv_response(columns, ([row[column] for column in columns] for row in rows), "finance-report")
    return rows


@router.get("/{kind}")
def transactions(
    kind: TransactionKind, principal: Reader, db: Db, offset: int = Query(0, ge=0),
    date_from: date | None = None, date_to: date | None = None,
    export: Literal["csv"] | None = None,
):
    model = MODELS[kind]
    query = select(model).order_by(model.occurred_on.desc(), model.id)
    if export or date_from or date_to:
        start, end = report_period(date_from, date_to)
        query = query.where(model.occurred_on.between(start, end))
    if export:
        columns = [column.name for column in model.__table__.columns]
        rows = list(db.scalars(query.limit(10001)))
        if len(rows) > 10000:
            raise HTTPException(422, "Reduce the date range to export at most 10,000 transactions.")
        return csv_response(columns, ([getattr(row, column) for column in columns] for row in rows), kind)
    return [transaction_output(row) for row in db.scalars(query.offset(offset).limit(50))]
