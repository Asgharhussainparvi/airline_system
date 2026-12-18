import os
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


@pytest.mark.skipif(not os.getenv("AIRLINE_MIGRATION_TEST_URL"), reason="requires an isolated PostgreSQL test database")
def test_existing_bookings_and_customer_rows_survive_upgrade(monkeypatch):
    url = make_url(os.environ["AIRLINE_MIGRATION_TEST_URL"])
    schema = f"migration_test_{uuid4().hex}"
    control = create_engine(url)
    scoped_url = url.update_query_dict({"options": "-csearch_path=" + schema})
    scoped = create_engine(scoped_url)
    config = Config("alembic.ini")
    monkeypatch.setenv("MIGRATION_DATABASE_URL", scoped_url.render_as_string(hide_password=False))
    with control.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        command.upgrade(config, "1016ce337259")
        with scoped.begin() as connection:
            customer = connection.scalar(text(
                "INSERT INTO customers (display_name, email) VALUES ('Legacy customer', 'legacy@example.com') RETURNING id"
            ))
            connection.execute(text("""
                INSERT INTO bookings (customer_id, provider, offer_id, status, total_amount, provider_payload)
                VALUES (:customer, 'duffel_test', 'off_legacy', 'created', '23.56', '{"recovery_state":"completed"}')
            """), {"customer": customer})
            connection.execute(text("INSERT INTO agent_conversations (messages) VALUES ('[]')"))

        command.upgrade(config, "head")
        with scoped.connect() as connection:
            booking = connection.execute(text(
                "SELECT customer_id, booking_amount, total_amount, provider_payload FROM bookings"
            )).one()
            assert booking.customer_id == customer
            assert booking.booking_amount == Decimal("23.56")
            assert booking.total_amount == "23.56"
            assert booking.provider_payload == {"recovery_state": "completed"}
            assert connection.scalar(text("SELECT email FROM customers")) == "legacy@example.com"
            assert connection.scalar(text("SELECT count(*) FROM agent_conversations WHERE owner_id IS NULL")) == 1
            assert connection.scalar(text("SELECT count(*) FROM users")) == 0
            assert connection.scalar(text(
                "SELECT count(*) FROM role_permissions WHERE role = 'support_agent' AND permission = 'support.manage'"
            )) == 1
    finally:
        scoped.dispose()
        with control.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        control.dispose()
