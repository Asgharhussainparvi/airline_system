
import pytest
from pydantic import ValidationError

from app.schemas import (
    AgentPassengerInput,
    BookingCreate,
    FlightSearchRequest,
    PassengerInput,
)

def valid_passenger_data() -> dict:
    return {
        "provider_passenger_id": "pas_test_123",
        "given_name": "Test",
        "family_name": "Passenger",
        "born_on": "1990-01-01",
        "email": "test@example.com",
        "phone_number": "+441234567890",
    }


def test_flight_search_request_normalizes_contract_fields() -> None:
    payload = FlightSearchRequest(
        origin="lhr", destination="jfk", departure_date="2027-02-15", adults=2
    )
    assert payload.origin == "lhr"
    assert payload.destination == "jfk"
    assert payload.adults == 2


def test_booking_create_requires_passenger_and_offer() -> None:
    payload = BookingCreate(
        offer_id="off_test_123",
        passengers=[valid_passenger_data()],
    )
    assert payload.offer_id == "off_test_123"
    assert len(payload.passengers) == 1


def test_passenger_accepts_valid_data_without_optional_title() -> None:
    payload = PassengerInput(**valid_passenger_data())

    assert payload.given_name == "Test"
    assert payload.title is None


def test_passenger_strips_name_whitespace() -> None:
    data = valid_passenger_data()
    data["given_name"] = "  John  "
    data["family_name"] = "  Smith  "

    payload = PassengerInput(**data)

    assert payload.given_name == "John"
    assert payload.family_name == "Smith"


@pytest.mark.parametrize(
    "date_of_birth",
    ["2026-02-30", "2027-01-01", "invalid-date"],
)
def test_passenger_rejects_invalid_or_future_birth_date(
    date_of_birth: str,
) -> None:
    data = valid_passenger_data()
    data["born_on"] = date_of_birth

    with pytest.raises(ValidationError):
        PassengerInput(**data)


@pytest.mark.parametrize(
    "phone",
    ["abc123456", "123", "+44-12-AB-345"],
)
def test_passenger_rejects_invalid_phone_number(phone: str) -> None:
    data = valid_passenger_data()
    data["phone_number"] = phone

    with pytest.raises(ValidationError):
        PassengerInput(**data)


def test_passenger_rejects_invalid_email() -> None:
    data = valid_passenger_data()
    data["email"] = "not-an-email"

    with pytest.raises(ValidationError):
        PassengerInput(**data)


def test_passenger_rejects_blank_name() -> None:
    data = valid_passenger_data()
    data["given_name"] = "   "

    with pytest.raises(ValidationError):
        PassengerInput(**data)

@pytest.mark.parametrize(
    "phone",
    [
        "+923001234567",
        "+441234567890",
        "+971501234567",
    ],
)
def test_passenger_accepts_e164_phone_numbers(phone: str) -> None:
    data = valid_passenger_data()
    data["phone_number"] = phone

    payload = PassengerInput(**data)

    assert payload.phone_number == phone


@pytest.mark.parametrize(
    "phone",
    [
        "03001234567",
        "923001234567",
        "+0123456789",
        "+92300 1234567",
        "+92300-1234567",
        "+1234567",
        "+1234567890123456",
    ],
)
def test_passenger_rejects_non_e164_phone_numbers(phone: str) -> None:
    data = valid_passenger_data()
    data["phone_number"] = phone

    with pytest.raises(ValidationError):
        PassengerInput(**data)


def test_agent_passenger_accepts_e164_phone_number() -> None:
    data = valid_passenger_data()
    data.pop("provider_passenger_id")

    payload = AgentPassengerInput(**data)

    assert payload.phone_number == "+441234567890"


def test_agent_passenger_rejects_local_phone_number() -> None:
    data = valid_passenger_data()
    data.pop("provider_passenger_id")
    data["phone_number"] = "03001234567"

    with pytest.raises(ValidationError):
        AgentPassengerInput(**data)