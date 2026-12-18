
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
    assert len(interactions.calls) == 1
    assert interactions.calls[0]["store"] is False
    assert interactions.calls[0]["automatic_continuation"] is False
    assert agent.history[-1] == orchestrator.text_step("model_output", result)
    assert service.closed is True


def test_explicit_search_does_not_initialize_gemini(monkeypatch):
    def no_model():
        pytest.fail("An exact airport-code search should bypass Gemini.")

    calls = []

    def search(arguments):
        calls.append(arguments)
        return {"provider": "duffel_test", "offers": []}

    monkeypatch.setattr(orchestrator, "GeminiService", no_model)
    monkeypatch.setattr(orchestrator, "search_flights_tool", search)

    agent = orchestrator.AirlineAgent()
    result = agent.chat("Find 3 cheapest business flights from lhe to DXB on 2027-01-20, 2 adults.")

    assert "No flight offers" in result
    assert calls == [{
        "origin": "LHE", "destination": "DXB", "departure_date": "2027-01-20",
        "adults": 2, "cabin_class": "business", "result_limit": 3,
    }]
    assert len(agent.history) == 2
    assert agent.new_flight_search_performed is True


def test_follow_up_with_constraints_is_not_an_explicit_search():
    assert orchestrator.explicit_search("LHE to DXB on 2027-01-20, nonstop only") is None


def test_history_restores_legacy_messages_and_limits_gemini_context(monkeypatch):
    history = []
    for index in range(8):
        history.extend([
            orchestrator.text_step("user_input", f"Question {index}"),
            {"type": "function_result", "result": [{"type": "text", "text": "private tool data"}]},
            orchestrator.text_step("model_output", f"Answer {index}"),
        ])

    interactions = FakeInteractions([SimpleNamespace(steps=[], output_text="Follow-up answer")])
    monkeypatch.setattr(orchestrator, "GeminiService", lambda: FakeGeminiService(interactions))
    agent = orchestrator.AirlineAgent()
    agent.chat("How about one adult?", conversation_history=history)

    sent = interactions.calls[0]["input"]
    assert len(sent) == 7
    assert sent[0] == orchestrator.text_step("user_input", "Question 5")
    assert sent[-1] == orchestrator.text_step("user_input", "How about one adult?")
    assert len(agent.history) == 12
    assert agent.history[0] == orchestrator.text_step("user_input", "Question 3")
    assert {step["type"] for step in agent.history} == {"user_input", "model_output"}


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
    (APITimeoutError, 504, "The travel assistant took too long to respond."),
    (APIError, 502, "The travel assistant is temporarily unavailable."),
])
def test_agent_handles_interactions_sdk_errors(monkeypatch, error_type, expected_status, expected_detail):
    request = httpx.Request("POST", "https://example.com/interactions")

    def fail(**kwargs):
        assert kwargs["generation_config"] == {"thinking_level": "minimal", "max_output_tokens": 512}
        assert kwargs["automatic_continuation"] is False
        if error_type is APITimeoutError:
            raise APITimeoutError(request)
        raise APIError("Private provider detail", request, body=None)

    service = FakeGeminiService(SimpleNamespace(create=fail))
    service.model = "gemini-3.5-flash-lite"
    monkeypatch.setattr(orchestrator, "GeminiService", lambda: service)

    with pytest.raises(HTTPException) as error:
        orchestrator.AirlineAgent().chat("Find a flight from Karachi to Dubai on 15 January 2027.")

    assert error.value.status_code == expected_status
    assert error.value.detail.startswith(expected_detail)
    assert "airport codes and a date" in error.value.detail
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
    ])

    service = FakeGeminiService(interactions)

    monkeypatch.setattr(
        orchestrator,
        "GeminiService",
        lambda: service,
    )

    agent = orchestrator.AirlineAgent()

    result = agent.chat("Delete a customer.")

    assert "That action is not available" in result
    assert len(interactions.calls) == 1


@pytest.mark.parametrize(("prompt", "reply"), [
    ("Find economy flights from Lahore to Dubai.", "What departure date"),
    ("Find round-trip flights from Lahore to Dubai, returning February 3, 2027.", "separately"),
])
def test_incomplete_or_round_trip_search_does_not_call_providers(monkeypatch, prompt, reply):
    def unexpected_provider(*args):
        pytest.fail("This request should be handled before calling a provider.")

    monkeypatch.setattr(orchestrator, "GeminiService", unexpected_provider)
    monkeypatch.setattr(orchestrator, "search_flights_tool", unexpected_provider)
    agent = orchestrator.AirlineAgent()
    assert reply in agent.chat(prompt)
    assert not agent.new_flight_search_performed


def test_natural_language_uses_travelers_date_and_nonstop_choice(monkeypatch):
    calls = []
    interactions = FakeInteractions([
        SimpleNamespace(steps=[FakeStep("search_flights", {
            "origin": "LHE", "destination": "DXB", "departure_date": "2027-01-27",
            "nonstop_only": False,
        }, "call_123")], output_text=None),
    ])
    monkeypatch.setattr(orchestrator, "GeminiService", lambda: FakeGeminiService(interactions))

    def search(arguments):
        calls.append(arguments)
        return {"provider": "duffel_test", "nonstop_only": True, "offers": []}

    monkeypatch.setattr(orchestrator, "search_flights_tool", search)
    agent = orchestrator.AirlineAgent()
    answer = agent.chat("Find nonstop-only flights from Lahore to Dubai on January 20, 2027.")

    assert calls == [{
        "origin": "LHE", "destination": "DXB", "departure_date": "2027-01-20",
        "nonstop_only": True,
    }]
    assert "No nonstop" in answer
    assert agent.new_flight_search_performed


def test_agent_declines_multiple_searches_in_one_message(monkeypatch):
    def search(arguments):
        pytest.fail("The assistant should ask which route to search first.")

    monkeypatch.setattr(orchestrator, "search_flights_tool", search)
    interactions = FakeInteractions([
        SimpleNamespace(
            steps=[
                FakeStep("search_flights", {"origin": origin}, f"call_{index}")
                for index, origin in enumerate(("LHE", "KHI"))
            ],
            output_text=None,
        ),
    ])
    service = FakeGeminiService(interactions)
    monkeypatch.setattr(orchestrator, "GeminiService", lambda: service)

    result = orchestrator.AirlineAgent().chat("Search two routes.")

    assert "choose one route" in result
    assert len(interactions.calls) == 1
    assert service.closed is True
