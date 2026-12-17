import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    JSON,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db import Base


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (CheckConstraint("status IN ('active', 'inactive')", name="ck_customers_status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Airline(Base):
    __tablename__ = "airlines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="active", server_default="active")


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("status IN ('created', 'confirmed', 'failed', 'cancelled')", name="ck_bookings_status"),
        Index("ix_bookings_customer_created", "customer_id", "created_at"),
        Index("ix_bookings_customer_departure", "customer_id", "departing_at"),
        Index("ix_bookings_status_created", "status", "created_at"),
        Index("ix_bookings_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, default="duffel")
    provider_reference: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    offer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True,
    )
    request_fingerprint: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created")
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    total_amount: Mapped[str | None] = mapped_column(String(30), nullable=True)
    booking_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    departing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    marketing_airline: Mapped[str | None] = mapped_column(String(3))
    live_mode: Mapped[bool] = mapped_column(default=False, nullable=False, server_default=text("false"))
    provider_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    passengers: Mapped[list["Passenger"]] = relationship(back_populates="booking", cascade="all, delete-orphan")

    @validates("total_amount")
    def normalize_booking_amount(self, key: str, value: str | None) -> str | None:
        self.booking_amount = None
        if value is not None:
            try:
                amount = Decimal(value)
                if amount.is_finite() and 0 <= amount < Decimal("1000000000000"):
                    self.booking_amount = amount
            except (InvalidOperation, TypeError):
                pass
        return value

    @validates("provider_payload")
    def set_itinerary_metadata(self, key: str, payload: dict) -> dict:
        if isinstance(payload, dict) and payload.get("slices"):
            from app.services.itinerary import first_departure, itinerary_segments

            self.departing_at = first_departure(payload)
            segments = itinerary_segments(payload)
            airline = segments[0]["airline_code"] if segments else None
            self.marketing_airline = airline if isinstance(airline, str) and len(airline) <= 3 else None
        return payload


class Passenger(Base):
    __tablename__ = "passengers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_passenger_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)
    born_on: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str | None] = mapped_column(String(10), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(40), nullable=False)
    booking: Mapped[Booking] = relationship(back_populates="passengers")


class AgentConversation(Base):
    __tablename__ = "agent_conversations"
    __table_args__ = (
    UniqueConstraint("booking_id", name="uq_agent_conversations_booking_id"),
)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    messages: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    flight_search_results: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    selected_offer_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)

    booking_id: Mapped[uuid.UUID | None] = mapped_column(
    UUID(as_uuid=True),
    ForeignKey(
        "bookings.id",
        ondelete="SET NULL",
        name="fk_agent_conversations_booking_id_bookings",
    ),
    nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )



class AgentPassengerDraft(Base):
    __tablename__ = "agent_passenger_drafts"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "provider_passenger_id",
            name="uq_agent_passenger_draft_conversation_passenger",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    provider_passenger_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)
    born_on: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str | None] = mapped_column(String(10), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(40), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
