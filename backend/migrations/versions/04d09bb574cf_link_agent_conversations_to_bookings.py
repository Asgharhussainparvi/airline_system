"""link agent conversations to bookings

Revision ID: 04d09bb574cf
Revises: 056f07b36276
Create Date: 2026-11-29 23:33:44.471248

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '04d09bb574cf'
down_revision: Union[str, Sequence[str], None] = '056f07b36276'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_conversations",
        sa.Column("booking_id", sa.UUID(), nullable=True),
    )
    op.create_unique_constraint(
        "uq_agent_conversations_booking_id",
        "agent_conversations",
        ["booking_id"],
    )
    op.create_foreign_key(
        "fk_agent_conversations_booking_id_bookings",
        "agent_conversations",
        "bookings",
        ["booking_id"],
        ["id"],
        ondelete="SET NULL",
    )

def downgrade() -> None:
    op.drop_constraint(
        "fk_agent_conversations_booking_id_bookings",
        "agent_conversations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_agent_conversations_booking_id",
        "agent_conversations",
        type_="unique",
    )
    op.drop_column("agent_conversations", "booking_id")