import os
from datetime import UTC, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Airline, Booking, Customer
from app.operations import Payment, Refund
from app.security import Principal, current_principal, now, require

router = APIRouter(prefix="/admin", tags=["Operations reporting"])
Db = Annotated[Session, Depends(get_db)]
Employee = Annotated[Principal, Depends(current_principal)]
Reporter = Annotated[Principal, Depends(require("report.read"))]


def series(db: Session, model, unit: str, since: datetime):
    period = func.date_trunc(unit, func.timezone("UTC", model.created_at)).label("period")
    rows = db.execute(select(period, func.count()).where(model.created_at >= since)
                      .group_by(period).order_by(period))
    return [{"label": bucket.date().isoformat(), "count": count} for bucket, count in rows]


@router.get("/dashboard")
def dashboard(principal: Employee, db: Db):
    if principal.role == "customer":
        raise HTTPException(403, "Employee access is required.")
    overview = {}
    current = now()
    day = datetime.combine(current.date(), time.min, UTC)
    if principal.can("booking.read"):
        counts = dict(db.execute(select(Booking.status, func.count()).group_by(Booking.status)).all())
        overview.update(
            total_bookings=sum(counts.values()), todays_bookings=db.scalar(
                select(func.count()).select_from(Booking).where(Booking.created_at >= day)),
            pending_bookings=counts.get("created", 0), confirmed_bookings=counts.get("confirmed", 0),
            cancelled_bookings=counts.get("cancelled", 0), status_distribution=counts,
        )
    if principal.can("customer.read"):
        overview["total_customers"] = db.scalar(select(func.count()).select_from(Customer))
    if principal.can("airline.read"):
        overview["active_airlines"] = db.scalar(select(func.count()).select_from(Airline).where(Airline.status == "active"))
    if principal.can("finance.read"):
        for key, model in (("collected", Payment), ("refunded", Refund)):
            overview[key] = {
                currency: str(amount) for currency, amount in db.execute(
                    select(model.currency, func.sum(model.amount)).where(model.status == "settled")
                    .group_by(model.currency))
            }
    return overview


@router.get("/reports")
def reports(principal: Reporter, db: Db):
    current = now()
    day = datetime.combine(current.date(), time.min, UTC)
    airlines = db.execute(select(Booking.marketing_airline, func.count())
                          .where(Booking.created_at >= day - timedelta(days=365))
                          .group_by(Booking.marketing_airline).order_by(func.count().desc()).limit(20))
    return {
        "daily_bookings": series(db, Booking, "day", day - timedelta(days=29)),
        "monthly_bookings": series(db, Booking, "month", day - timedelta(days=365)),
        "customer_growth": series(db, Customer, "month", day - timedelta(days=365)),
        "airline_bookings": [{"label": airline or "Unknown", "count": count} for airline, count in airlines],
    }


@router.get("/settings")
def settings(principal: Annotated[Principal, Depends(require("settings.read"))]):
    return {
        "environment": os.getenv("APP_ENV", "development"),
        "flight_provider": "Duffel Test Mode",
        "account_email_configured": all(os.getenv(key) for key in ("SMTP_HOST", "SMTP_FROM", "PUBLIC_FRONTEND_URL")),
        "ai_configured": bool(os.getenv("GEMINI_API_KEY")),
        "reporting_timezone": "UTC",
    }
