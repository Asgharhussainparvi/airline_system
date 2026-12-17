"""add accounts and airline operations

Revision ID: e48b02aa613d
Revises: 1016ce337259
Create Date: 2026-12-17 19:53:27.371743

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e48b02aa613d'
down_revision: Union[str, Sequence[str], None] = '1016ce337259'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('auth_rate_limits',
        sa.Column('key', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('key')
    )
    op.create_index(op.f('ix_auth_rate_limits_expires_at'), 'auth_rate_limits', ['expires_at'], unique=False)
    op.create_table('expenses',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('category', sa.String(length=100), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('reference', sa.String(length=120), nullable=False),
        sa.Column('occurred_on', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('amount > 0', name='ck_expense_amount'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference')
    )
    op.create_index(op.f('ix_expenses_occurred_on'), 'expenses', ['occurred_on'], unique=False)
    op.create_table('permissions',
        sa.Column('name', sa.String(length=48), nullable=False),
        sa.PrimaryKeyConstraint('name')
    )
    op.create_table('roles',
        sa.Column('name', sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint('name')
    )
    op.create_table('passenger_profiles',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('customer_id', sa.UUID(), nullable=False),
        sa.Column('given_name', sa.String(length=100), nullable=False),
        sa.Column('family_name', sa.String(length=100), nullable=False),
        sa.Column('born_on', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_passenger_profiles_customer_id'), 'passenger_profiles', ['customer_id'], unique=False)
    op.create_table('role_permissions',
        sa.Column('role', sa.String(length=32), nullable=False),
        sa.Column('permission', sa.String(length=48), nullable=False),
        sa.ForeignKeyConstraint(['permission'], ['permissions.name'], ),
        sa.ForeignKeyConstraint(['role'], ['roles.name'], ),
        sa.PrimaryKeyConstraint('role', 'permission')
    )
    op.create_table('users',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=True),
        sa.Column('active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('customer_id', sa.UUID(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('customer_id'),
        sa.UniqueConstraint('email')
    )
    op.create_table('audit_logs',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('actor_id', sa.Uuid(), nullable=True),
        sa.Column('action', sa.String(length=80), nullable=False),
        sa.Column('resource_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_actor_id'), 'audit_logs', ['actor_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_audit_logs_resource_id'), 'audit_logs', ['resource_id'], unique=False)
    op.create_table('cancellation_requests',
        sa.Column('booking_id', sa.UUID(), nullable=False),
        sa.Column('requester_id', sa.Uuid(), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='requested', nullable=False),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('provider_cancellation_id', sa.String(length=100), nullable=True),
        sa.Column('provider_refund_amount', sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column('provider_refund_currency', sa.String(length=3), nullable=True),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('requested', 'confirmed', 'declined')", name='ck_cancel_status'),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['requester_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('booking_id'),
        sa.UniqueConstraint('provider_cancellation_id')
    )
    op.create_index(op.f('ix_cancellation_requests_status'), 'cancellation_requests', ['status'], unique=False)
    op.create_table('login_sessions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('access_hash', sa.String(length=64), nullable=False),
        sa.Column('refresh_hash', sa.String(length=64), nullable=False),
        sa.Column('access_expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('access_hash'),
        sa.UniqueConstraint('refresh_hash')
    )
    op.create_index(op.f('ix_login_sessions_expires_at'), 'login_sessions', ['expires_at'], unique=False)
    op.create_index(op.f('ix_login_sessions_user_id'), 'login_sessions', ['user_id'], unique=False)
    op.create_table('notifications',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('subject', sa.String(length=140), nullable=False),
        sa.Column('message', sa.String(length=1000), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)
    op.create_table('password_reset_tokens',
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('purpose', sa.String(length=16), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('digest')
    )
    op.create_index(op.f('ix_password_reset_tokens_expires_at'), 'password_reset_tokens', ['expires_at'], unique=False)
    op.create_index(op.f('ix_password_reset_tokens_user_id'), 'password_reset_tokens', ['user_id'], unique=False)
    op.create_table('payments',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('booking_id', sa.UUID(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('reference', sa.String(length=120), nullable=False),
        sa.Column('occurred_on', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'settled', 'failed')", name='ck_payment_status'),
        sa.CheckConstraint('amount > 0', name='ck_payment_amount'),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference')
    )
    op.create_index(op.f('ix_payments_booking_id'), 'payments', ['booking_id'], unique=False)
    op.create_index(op.f('ix_payments_occurred_on'), 'payments', ['occurred_on'], unique=False)
    op.create_index(op.f('ix_payments_status'), 'payments', ['status'], unique=False)
    op.create_table('user_roles',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('role', sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(['role'], ['roles.name'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('refunds',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('payment_id', sa.Uuid(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('reference', sa.String(length=120), nullable=False),
        sa.Column('occurred_on', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'settled', 'failed')", name='ck_refund_status'),
        sa.CheckConstraint('amount > 0', name='ck_refund_amount'),
        sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference')
    )
    op.create_index(op.f('ix_refunds_occurred_on'), 'refunds', ['occurred_on'], unique=False)
    op.create_index(op.f('ix_refunds_payment_id'), 'refunds', ['payment_id'], unique=False)
    op.create_index(op.f('ix_refunds_status'), 'refunds', ['status'], unique=False)
    op.add_column('agent_conversations', sa.Column('owner_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_agent_conversations_owner_id'), 'agent_conversations', ['owner_id'], unique=False)
    op.create_foreign_key('fk_agent_conversations_owner_id_users', 'agent_conversations', 'users', ['owner_id'], ['id'], ondelete='SET NULL')
    op.add_column('bookings', sa.Column('booking_amount', sa.Numeric(precision=18, scale=6), nullable=True))
    op.add_column('bookings', sa.Column('departing_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('bookings', sa.Column('marketing_airline', sa.String(length=3), nullable=True))
    op.create_index('ix_bookings_created_at', 'bookings', ['created_at'], unique=False)
    op.create_index('ix_bookings_customer_created', 'bookings', ['customer_id', 'created_at'], unique=False)
    op.create_index('ix_bookings_customer_departure', 'bookings', ['customer_id', 'departing_at'], unique=False)
    op.create_index('ix_bookings_status_created', 'bookings', ['status', 'created_at'], unique=False)

    op.bulk_insert(sa.table("roles", sa.column("name", sa.String())), [
        {"name": "admin"},
        {"name": "manager"},
        {"name": "booking_agent"},
        {"name": "support_agent"},
        {"name": "customer"},
    ])
    op.bulk_insert(sa.table("permissions", sa.column("name", sa.String())), [
        {"name": "airline.read"},
        {"name": "airline.write"},
        {"name": "assistant.use"},
        {"name": "audit.read"},
        {"name": "booking.cancel"},
        {"name": "booking.create"},
        {"name": "booking.read"},
        {"name": "booking.reconcile"},
        {"name": "booking.recover"},
        {"name": "customer.read"},
        {"name": "customer.write"},
        {"name": "employee.manage"},
        {"name": "finance.read"},
        {"name": "finance.write"},
        {"name": "flight.search"},
        {"name": "notification.send"},
        {"name": "report.read"},
        {"name": "settings.read"},
    ])
    op.bulk_insert(sa.table("role_permissions", sa.column("role", sa.String()), sa.column("permission", sa.String())), [
        {"role": "admin", "permission": "airline.read"},
        {"role": "admin", "permission": "airline.write"},
        {"role": "admin", "permission": "assistant.use"},
        {"role": "admin", "permission": "audit.read"},
        {"role": "admin", "permission": "booking.cancel"},
        {"role": "admin", "permission": "booking.create"},
        {"role": "admin", "permission": "booking.read"},
        {"role": "admin", "permission": "booking.reconcile"},
        {"role": "admin", "permission": "booking.recover"},
        {"role": "admin", "permission": "customer.read"},
        {"role": "admin", "permission": "customer.write"},
        {"role": "admin", "permission": "employee.manage"},
        {"role": "admin", "permission": "finance.read"},
        {"role": "admin", "permission": "finance.write"},
        {"role": "admin", "permission": "flight.search"},
        {"role": "admin", "permission": "notification.send"},
        {"role": "admin", "permission": "report.read"},
        {"role": "admin", "permission": "settings.read"},
        {"role": "manager", "permission": "airline.read"},
        {"role": "manager", "permission": "airline.write"},
        {"role": "manager", "permission": "assistant.use"},
        {"role": "manager", "permission": "booking.cancel"},
        {"role": "manager", "permission": "booking.create"},
        {"role": "manager", "permission": "booking.read"},
        {"role": "manager", "permission": "booking.reconcile"},
        {"role": "manager", "permission": "booking.recover"},
        {"role": "manager", "permission": "customer.read"},
        {"role": "manager", "permission": "customer.write"},
        {"role": "manager", "permission": "finance.read"},
        {"role": "manager", "permission": "flight.search"},
        {"role": "manager", "permission": "notification.send"},
        {"role": "manager", "permission": "report.read"},
        {"role": "booking_agent", "permission": "airline.read"},
        {"role": "booking_agent", "permission": "assistant.use"},
        {"role": "booking_agent", "permission": "booking.create"},
        {"role": "booking_agent", "permission": "booking.read"},
        {"role": "booking_agent", "permission": "booking.reconcile"},
        {"role": "booking_agent", "permission": "customer.read"},
        {"role": "booking_agent", "permission": "flight.search"},
        {"role": "support_agent", "permission": "booking.read"},
        {"role": "support_agent", "permission": "customer.read"},
        {"role": "support_agent", "permission": "notification.send"},
        {"role": "customer", "permission": "assistant.use"},
        {"role": "customer", "permission": "booking.create"},
        {"role": "customer", "permission": "booking.read"},
        {"role": "customer", "permission": "flight.search"},
    ])
    op.execute(r"""
        UPDATE bookings SET booking_amount = total_amount::numeric
        WHERE total_amount ~ '^[0-9]{1,12}(\.[0-9]{1,6})?$'
    """)


def downgrade() -> None:
    raise RuntimeError("Roll back the application or use a reviewed restore to preserve new account and finance records.")
