"""Add customer support requests and grant support permissions."""

import sqlalchemy as sa
from alembic import op


revision = "d7a6c28b95ab"
down_revision = "e48b02aa613d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "support_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("subject", sa.String(140), nullable=False),
        sa.Column("message", sa.String(2000), nullable=False),
        sa.Column("response", sa.String(2000)),
        sa.Column("answered_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_support_requests_user_id", "support_requests", ["user_id"])
    op.execute("INSERT INTO permissions (name) VALUES ('support.manage')")
    op.execute("""
        INSERT INTO role_permissions (role, permission)
        VALUES ('admin', 'support.manage'), ('manager', 'support.manage'),
               ('support_agent', 'support.manage')
    """)


def downgrade() -> None:
    raise RuntimeError("Roll back the application or use a reviewed restore to preserve support history.")
