
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from google.genai._interactions_errors import APIError, APITimeoutError

from app.agent import orchestrator


class FakeStep:
    def __init__(self, name, arguments, call_id):
        self.type = "function_call"
        self.name = name
        self.arguments = arguments
        self.id = call_id

    def model_dump(self, **kwargs):
        return {
            "type": self.type,
            "name": self.name,
            "arguments": self.arguments,
            "id": self.id,
        }


class FakeInteractions:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class FakeGeminiService:
    def __init__(self, interactions):
        self.model = "gemini-test-model"
        self.client = SimpleNamespace(interactions=interactions)
        self.closed = False

    def close(self):
        self.closed = True


def test_formatter_returns_structured_flight_details():
    result = {
        "provider": "duffel_test",
        "total_offers_found": 1,
        "offers_returned": 1,
        "offers": [
            {
                "offer_id": "offer_123",
                "airline": "Duffel Airways",
                "price": "71.44",
                "currency": "EUR",
                "stops": 0,
                "segments": [
                    {
                        "origin": "KHI",
                        "destination": "DXB",
                        "flight_number": "DA123",
                        "marketing_airline": "Duffel Airways",
                        "operating_airline": "Duffel Airways",
                        "departure": "2027-01-15T10:50:00",
                        "arrival": "2027-01-15T12:00:00",
                        "duration": "PT2H10M",
                        "baggage": [],
                    }
                ],
            }
        ],
    }

    output = orchestrator.format_flight_search_result(result)

    assert "Duffel Airways" in output
    assert "71.44 EUR" in output
    assert "KHI" in output
    assert "DXB" in output
    assert "DA123" in output


def test_formatter_handles_empty_offers():
    result = {
        "provider": "duffel_test",
        "total_offers_found": 0,
        "offers_returned": 0,
        "offers": [],
    }

    output = orchestrator.format_flight_search_result(result)

    assert "No flight offers" in output


def test_formatter_rejects_invalid_provider():
    result = {
        "provider": "unknown_provider",
        "offers": [],
    }

    output = orchestrator.format_flight_search_result(result)

    assert "provider response was invalid" in output


def test_formatter_handles_missing_segments():
    result = {
        "provider": "duffel_test",
        "total_offers_found": 1,
        "offers_returned": 1,
        "offers": [
            {
                "offer_id": "offer_456",
                "airline": "Test Airline",
                "price": "100.00",
                "currency": "EUR",
                "stops": 0,
                "segments": [],
            }
        ],
    }

    output = orchestrator.format_flight_search_result(result)

    assert "Test Airline" in output
    assert "**Flight details:** Not provided" in output


def test_agent_executes_search_tool_and_returns_response(monkeypatch):
    search_calls = []

    def fake_search(arguments):
        search_calls.append(arguments)
        return {
    "provider": "duffel_test",
    "total_offers_found": 1,
    "offers_returned": 1,
    "offers": [
        {
            "offer_id": "offer_123",
            "airline": "Duffel Airways",
            "price": "71.44",
            "currency": "EUR",
            "stops": 0,
            "segments": [
                {
                    "origin": "KHI",
                    "destination": "DXB",
                    "flight_number": "DA123",
                    "marketing_airline": "Duffel Airways",
                    "operating_airline": "Duffel Airways",
                    "departure": "2027-01-15T10:50:00",
                    "arrival": "2027-01-15T12:00:00",
                    "duration": "PT2H10M",
                    "baggage": [],
                }
            ],
        }
    ],
}

    monkeypatch.setattr(
        orchestrator,
        "search_flights_tool",
        fake_search,
    )

    function_step = FakeStep(
        "search_flights",
        {
            "origin": "KHI",
            "destination": "DXB",
            "departure_date": "2027-01-15",
        },
        "call_123",
    )

    interactions = FakeInteractions([
        SimpleNamespace(
            steps=[function_step],
            output_text=None,
        ),
        SimpleNamespace(
            steps=[],
            output_text="I found one flight offer.",
        ),
    ])

    service = FakeGeminiService(interactions)

    monkeypatch.setattr(
        orchestrator,
        "GeminiService",
        lambda: service,
    )

    agent = orchestrator.AirlineAgent()

    result = agent.chat(
        "Find a flight from Karachi to Dubai on 15 January 2027."
    )

    assert "Flight Search Results" in result
    assert "Duffel Test Mode" in result
    assert "Duffel Airways" in result
    assert "71.44 EUR" in result
    assert "KHI" in result
    assert "DXB" in result
    assert "offer_123" in result
    assert "not confirmed bookings or issued tickets" in result
    assert len(search_calls) == 1
    assert search_calls[0]["origin"] == "KHI"
    assert len(interactions.calls) == 2
    assert interactions.calls[0]["store"] is False

    second_input = interactions.calls[1]["input"]

    assert any(
        item.get("type") == "function_result"
        and item.get("call_id") == "call_123"
        for item in second_input
    )

    assert service.closed is True


def test_agent_rejects_empty_message(monkeypatch):
    service = FakeGeminiService(FakeInteractions([]))

    monkeypatch.setattr(
        orchestrator,
        "GeminiService",
        lambda: service,
    )

    agent = orchestrator.AirlineAgent()

    with pytest.raises(HTTPException) as exc_info:
        agent.chat("   ")

    assert exc_info.value.status_code == 422


@pytest.mark.parametrize("error_type, expected_status, expected_detail", [
    (APITimeoutError, 504, "The travel assistant took too long to respond. Please try again."),
    (APIError, 502, "The travel assistant is temporarily unavailable."),
])
def test_agent_handles_interactions_sdk_errors(monkeypatch, error_type, expected_status, expected_detail):
    request = httpx.Request("POST", "https://example.com/interactions")

    def fail(**kwargs):
        assert kwargs["generation_config"] == {"thinking_level": "low"}
        if error_type is APITimeoutError:
            raise APITimeoutError(request)
        raise APIError("Private provider detail", request, body=None)

    service = FakeGeminiService(SimpleNamespace(create=fail))
    service.model = "gemini-3.8-flash"
    monkeypatch.setattr(orchestrator, "GeminiService", lambda: service)

    with pytest.raises(HTTPException) as error:
        orchestrator.AirlineAgent().chat("Find a flight from Karachi to Dubai.")

    assert error.value.status_code == expected_status
    assert error.value.detail == expected_detail
    assert service.closed is True


def test_agent_blocks_unavailable_tool(monkeypatch):
    function_step = FakeStep(
        "delete_customer",
        {},
        "call_456",
    )

    interactions = FakeInteractions([
        SimpleNamespace(
            steps=[function_step],
            output_text=None,
        ),
        SimpleNamespace(
            steps=[],
            output_text="That action is not available.",
        ),
    ])

    service = FakeGeminiService(interactions)

    monkeypatch.setattr(
        orchestrator,
        "GeminiService",
        lambda: service,
    )

    agent = orchestrator.AirlineAgent()

    result = agent.chat("Delete a customer.")

    assert result == "That action is not available."

    second_input = interactions.calls[1]["input"]

    function_result = next(
        item for item in second_input
        if item.get("type") == "function_result"
    )

    assert function_result["name"] == "delete_customer"
    assert "not available" in function_result["result"][0]["text"]


def test_agent_enforces_tool_round_limit(monkeypatch):
    def fake_search(arguments):
        return {
                    "provider": "duffel_test",
                    "data": {"offers": [{"id": "offer_123"}]},
                }

    monkeypatch.setattr(
        orchestrator,
        "search_flights_tool",
        fake_search,
    )

    interactions = FakeInteractions([
        SimpleNamespace(
            steps=[
                FakeStep(
                    "search_flights",
                    {
                        "origin": "KHI",
                        "destination": "DXB",
                        "departure_date": "2027-01-15",
                    },
                    f"call_{index}",
                )
            ],
            output_text=None,
        )
        for index in range(5)
    ])

    service = FakeGeminiService(interactions)

    monkeypatch.setattr(
        orchestrator,
        "GeminiService",
        lambda: service,
    )

    agent = orchestrator.AirlineAgent()

    with pytest.raises(HTTPException) as exc_info:
        agent.chat("Search flights.")

    assert exc_info.value.status_code == 502
    assert len(interactions.calls) == 5
    assert service.closed is True


def test_sanitize_tool_result_removes_passenger_ids():
    result = {
        "provider": "duffel_test",
        "offers": [
            {
                "offer_id": "offer_123",
                "passenger_ids": ["pas_private_123"],
                "price": "71.44",
            }
        ],
    }

    safe_result = orchestrator.sanitize_tool_result_for_gemini(result)

    assert "passenger_ids" not in safe_result["offers"][0]
    assert result["offers"][0]["passenger_ids"] == ["pas_private_123"]
    assert safe_result["offers"][0]["price"] == "71.44"
