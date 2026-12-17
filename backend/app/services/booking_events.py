from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts import User
from app.models import Booking
from app.operations import Notification
from app.security import Principal, audit


def record_hold(db: Session, principal: Principal, booking: Booking, *, recovered: bool = False) -> None:
    audit(db, principal.id, "booking.hold_recovered" if recovered else "booking.hold_created", booking.id)
    if booking.customer_id is None:
        return
    customer = db.scalar(select(User).where(User.customer_id == booking.customer_id, User.active.is_(True)))
    if customer is not None:
        db.add(Notification(
            user_id=customer.id,
            subject="Test flight hold recorded",
            message=f"Duffel returned hold reference {booking.provider_reference}. This hold has no issued ticket.",
        ))
