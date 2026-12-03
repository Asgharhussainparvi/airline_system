import re
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator, field_validator


class CustomerCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    status: Literal["active", "inactive"] = "active"

    @field_validator("display_name")
    @classmethod
    def display_name_must_not_be_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Display name must not be blank.")
        return value


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    phone: str | None
    email: str | None
    status: str
    created_at: datetime


class AirlineCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=2, max_length=3, pattern=r"^[A-Z0-9]{2,3}$")
    name: str = Field(min_length=1, max_length=200)
    status: Literal["active", "inactive"] = "active"

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Airline name must not be blank.")
        return value


class AirlineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    status: str


class FlightSearchRequest(BaseModel):
    origin: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    destination: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    departure_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    adults: int = Field(default=1, ge=1, le=9)
    cabin_class: Literal["economy", "premium_economy", "business", "first"] = "economy"


class AgentFlightSearchRequest(FlightSearchRequest):
    result_limit: int = Field(default=10, ge=1, le=10)



class PassengerInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    provider_passenger_id: str = Field(min_length=1, max_length=100)
    given_name: str = Field(min_length=1, max_length=100)
    family_name: str = Field(min_length=1, max_length=100)
    born_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    title: str | None = Field(default=None, max_length=10)
    gender: Literal["m", "f", "male", "female"] | None = None
    email: EmailStr
    phone_number: str = Field(min_length=5, max_length=40)

    @field_validator("given_name", "family_name")
    @classmethod
    def validate_names(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Passenger name cannot be blank.")
        return value

    @field_validator("born_on")
    @classmethod
    def validate_date_of_birth(cls, value: str) -> str:
        try:
            birth_date = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Invalid date of birth.") from exc

        if birth_date > date.today():
            raise ValueError("Date of birth cannot be in the future.")

        return value

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, value: str) -> str:
        if not re.fullmatch(r"\+?[0-9\s().-]{5,40}", value):
            raise ValueError("Invalid phone number format.")

        digit_count = sum(character.isdigit() for character in value)

        if not 5 <= digit_count <= 20:
            raise ValueError("Phone number must contain 5 to 20 digits.")

        return value


class AgentPassengerInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    given_name: str = Field(min_length=1, max_length=100)
    family_name: str = Field(min_length=1, max_length=100)
    born_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    title: str | None = Field(default=None, max_length=10)
    gender: Literal["m", "f", "male", "female"] | None = None
    email: EmailStr
    phone_number: str = Field(min_length=5, max_length=40)

    @field_validator("given_name", "family_name")
    @classmethod
    def validate_names(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Passenger name cannot be blank.")
        return value

    @field_validator("born_on")
    @classmethod
    def validate_date_of_birth(cls, value: str) -> str:
        try:
            birth_date = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Invalid date of birth.") from exc

        if birth_date > date.today():
            raise ValueError("Date of birth cannot be in the future.")

        return value

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, value: str) -> str:
        if not re.fullmatch(r"\+?[0-9\s().-]{5,40}", value):
            raise ValueError("Invalid phone number format.")

        digit_count = sum(character.isdigit() for character in value)

        if not 5 <= digit_count <= 20:
            raise ValueError("Phone number must contain 5 to 20 digits.")

        return value


class AgentPassengerDetailsRequest(BaseModel):
    passengers: list[AgentPassengerInput] = Field(min_length=1, max_length=9)


class BookingCreate(BaseModel):
    offer_id: str = Field(min_length=1, max_length=100)
    customer_id: UUID | None = None
    passengers: list[PassengerInput] = Field(min_length=1, max_length=9)


class PassengerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    given_name: str
    family_name: str
    born_on: str
    email: str


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    customer_id: UUID | None
    provider: str
    provider_reference: str | None
    offer_id: str
    status: str
    currency: str | None
    total_amount: str | None
    live_mode: bool
    created_at: datetime
    passengers: list[PassengerRead]
    recovery_state: str | None = None
    provider_order_id: str | None = None

    @model_validator(mode="before")
    @classmethod
    def extract_provider_metadata(cls, data):
        if isinstance(data, dict):
            payload = data.get("provider_payload")
            if isinstance(payload, dict):
                return {
                    **data,
                    "recovery_state": payload.get("recovery_state"),
                    "provider_order_id": payload.get("id"),
                }
            return data

        payload = getattr(data, "provider_payload", None)
        if not isinstance(payload, dict):
            return data

        fields = (
            "id",
            "customer_id",
            "provider",
            "provider_reference",
            "offer_id",
            "status",
            "currency",
            "total_amount",
            "live_mode",
            "created_at",
            "passengers",
        )

        return {
            **{field: getattr(data, field, None) for field in fields},
            "recovery_state": payload.get("recovery_state"),
            "provider_order_id": payload.get("id"),
        }


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None


class AgentFlightSegmentRead(BaseModel):
    marketing_airline: str | None = None
    operating_airline: str | None = None
    flight_number: str | None = None
    origin: str | None = None
    destination: str | None = None
    departure: str | None = None
    arrival: str | None = None
    duration: str | None = None
    baggage: list[dict[str, Any]] = Field(default_factory=list)


class AgentFlightOfferRead(BaseModel):
    offer_id: str
    airline: str | None = None
    price: str | None = None
    currency: str | None = None
    live_mode: bool | None = None
    hold_eligible: bool = False
    requires_instant_payment: bool | None = None
    payment_required_by: datetime | None = None
    segments: list[AgentFlightSegmentRead] = Field(default_factory=list)
    stops: int = 0
    passenger_count: int = 0


class AgentChatResponse(BaseModel):
    response: str
    conversation_id: UUID
    provider: str | None = None
    offers: list[AgentFlightOfferRead] = Field(default_factory=list)


class AgentOfferSelectionRequest(BaseModel):
    offer_id: str = Field(min_length=1, max_length=100)


class AgentOfferSelectionResponse(BaseModel):
    conversation_id: UUID
    selected_offer_id: str
    message: str


class AgentBookingApprovalRequest(BaseModel):
    confirm: Literal[True]
