"""Link a verified traveler to an independently verified legacy customer record."""

import argparse
from uuid import UUID

from sqlalchemy import exists, select

from app.accounts import User, UserRole
from app.db import SessionLocal
from app.models import AgentConversation, Booking, Customer
from app.operations import PassengerProfile
from app.security import audit


def execute(user_id: UUID, legacy_id: UUID, reviewer_id: UUID) -> None:
    with SessionLocal.begin() as db:
        reviewer = db.get(User, reviewer_id)
        reviewer_role = db.get(UserRole, reviewer_id)
        if not reviewer or not reviewer.active or not reviewer_role or reviewer_role.role != "admin":
            raise SystemExit("An active administrator must authorize the mapping.")
        user = db.get(User, user_id, with_for_update=True)
        role = db.get(UserRole, user_id)
        if not user or not user.active or not user.verified_at or not user.customer_id or not role or role.role != "customer":
            raise SystemExit("Select an active, verified customer account.")
        old_id = user.customer_id
        if old_id == legacy_id:
            raise SystemExit("The account is already linked to this customer.")
        legacy = db.get(Customer, legacy_id, with_for_update=True)
        if not legacy or legacy.status != "active" or db.scalar(select(exists().where(User.customer_id == legacy_id))):
            raise SystemExit("The legacy customer must exist, be active, and have no linked account.")
        if any((
            db.scalar(select(exists().where(Booking.customer_id == old_id))),
            db.scalar(select(exists().where(PassengerProfile.customer_id == old_id))),
            db.scalar(select(exists().where(AgentConversation.owner_id == user.id))),
        )):
            raise SystemExit("The current profile has activity. Review a custom data migration before relinking.")

        confirmed = input(f"Enter {legacy_id} to confirm independent ownership review: ").strip()
        if confirmed != str(legacy_id):
            raise SystemExit("Mapping cancelled.")
        user.customer_id = legacy_id
        audit(db, reviewer.id, "customer.legacy_linked", legacy_id)
    print("Legacy customer linked. Existing customer records were retained.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", type=UUID, required=True)
    parser.add_argument("--legacy-customer", type=UUID, required=True)
    parser.add_argument("--approved-by", type=UUID, required=True)
    args = parser.parse_args()
    execute(args.user, args.legacy_customer, args.approved_by)


if __name__ == "__main__":
    main()
