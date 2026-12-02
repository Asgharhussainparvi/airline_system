"""add booking idempotency fields

Revision ID: 1016ce337259
Revises: 04d09bb574cf
Create Date: 2026-12-02 10:08:53.646536

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1016ce337259'
down_revision: Union[str, Sequence[str], None] = '04d09bb574cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "bookings",
        sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
    )
    op.create_unique_constraint(
        "uq_bookings_idempotency_key",
        "bookings",
        ["idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_bookings_idempotency_key",
        "bookings",
        type_="unique",
    )
    op.drop_column("bookings", "request_fingerprint")
    op.drop_column("bookings", "idempotency_key")