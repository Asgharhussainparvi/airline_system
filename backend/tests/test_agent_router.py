from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import (
    AgentConversation,
    AgentPassengerDraft,
    Booking,
    Passenger,
)
from app.agent.orchestrator import text_step
from app.routers import agent as agent_router
from app.routers import bookings as bookings_router

def test_agent_chat_returns_response(client, monkeypatch):
    class FakeAgent:
        def __init__(self):
            self.history = []
            self.flight_search_results = None
            self.new_flight_search_performed = False

        def chat(
            self,
            message,
            conversation_history=None,
            previous_flight_search_results=None,
        ):
            assert message == "Find flights from KHI to DXB."

            self.history = [
                *(conversation_history or []),
                {"role": "user", "content": message},
            ]
            self.flight_search_results = previous_flight_search_results

            return "Flight search test response."

    monkeypatch.setattr(agent_router, "AirlineAgent", FakeAgent)

    response = client.post(
        "/agent/chat",
        json={"message": "Find flights from KHI to DXB."},
    )

    assert response.status_code == 200

    data = response.json()
    assert data["response"] == "Flight search test response."
    assert data["conversation_id"] is not None


def test_agent_chat_continues_existing_conversation(client, db_session, monkeypatch):
    captured_history = []

    class FakeAgent:
        def __init__(self):
            self.history = []
            self.flight_search_results = None
            self.new_flight_search_performed = False


        def chat(
            self,
            message,
            conversation_history=None,
            previous_flight_search_results=None,
        ):
            captured_history.extend(conversation_history or [])

            self.history = [
                *(conversation_history or []),
                {"role": "user", "content": message},
            ]
            self.flight_search_results = previous_flight_search_results

            return "Conversation continued."

    monkeypatch.setattr(agent_router, "AirlineAgent", FakeAgent)

    first_response = client.post(
        "/agent/chat",
        json={"message": "Find flights from KHI to DXB."},
    )

    conversation_id = first_response.json()["conversation_id"]

    second_response = client.post(
        "/agent/chat",
        json={
            "message": "Show me more details.",
            "conversation_id": conversation_id,
        },
    )

    assert second_response.status_code == 200
    assert second_response.json()["conversation_id"] == conversation_id
    assert second_response.json()["response"] == "Conversation continued."

    assert captured_history == [
        {"role": "user", "content": "Find flights from KHI to DXB."}
    ]

    conversation = db_session.get(AgentConversation, conversation_id)

    assert len(conversation.messages) == 2
    assert conversation.messages[-1]["content"] == "Show me more details."


def test_agent_chat_returns_404_for_unknown_conversation(client):
    response = client.post(
        "/agent/chat",
        json={
            "message": "Continue my conversation.",
            "conversation_id": str(uuid4()),
        },
    )

    assert response.status_code == 404


def test_agent_chat_rejects_empty_message(client):
    response = client.post(
        "/agent/chat",
        json={"message": "   "},
    )

    assert response.status_code == 422


def test_recent_conversations_are_limited_and_reopen_saved_turns(client, db_session):
    history = []
    for turn in range(8):
        history.extend([
            text_step("user_input", f"Question {turn}"),
            {"type": "function_result", "result": [{"type": "text", "text": "Internal details"}]},
            text_step("model_output", f"Answer {turn}"),
        ])
    conversation = AgentConversation(messages=history)
    db_session.add_all([conversation, *(AgentConversation(messages=[]) for _ in range(6))])
    db_session.commit()

    listing = client.get("/agent/conversations", params={"page_size": 5})
    assert listing.status_code == 200
    assert len(listing.json()) == 5

    reopened = client.get(f"/agent/conversations/{conversation.id}")
    assert reopened.status_code == 200
    messages = reopened.json()["messages"]
    assert len(messages) == 12
    assert messages[0] == {"role": "user", "content": "Question 2"}
    assert messages[-1] == {"role": "assistant", "content": "Answer 7"}


def test_agent_chat_rejects_missing_message(client):
    response = client.post(
        "/agent/chat",
        json={},
    )

    assert response.status_code == 422


def test_select_flight_offer_successfully(client, db_session):
    conversation = AgentConversation(
        messages=[],
        flight_search_results={
            "provider": "duffel_test",
            "offers": [
                {
                    "offer_id": "off_test_001",
                    "price": "100.00",
                    "currency": "EUR",
                    "hold_eligible": True,
                    "requires_instant_payment": False,
                    "payment_required_by": None,
                },
                {
                    "offer_id": "off_test_002",
                    "price": "150.00",
                    "currency": "EUR",
                    "hold_eligible": True,
                    "requires_instant_payment": False,
                    "payment_required_by": None,
                },
            ],
        },
    )

    db_session.add(conversation)
    db_session.commit()
    db_session.refresh(conversation)

    response = client.post(
        f"/agent/conversations/{conversation.id}/select-offer",
        json={"offer_id": "off_test_001"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["selected_offer_id"] == "off_test_001"
    assert data["conversation_id"] == str(conversation.id)
    assert "No booking has been created" in data["message"]

    db_session.refresh(conversation)
    assert conversation.selected_offer_id == "off_test_001"


def test_select_flight_offer_rejects_invalid_offer(client, db_session):
    conversation = AgentConversation(
        messages=[],
        flight_search_results={
            "provider": "duffel_test",
            "offers": [
                {"offer_id": "off_test_001"},
            ],
        },
    )

    db_session.add(conversation)
    db_session.commit()

    response = client.post(
        f"/agent/conversations/{conversation.id}/select-offer",
        json={"offer_id": "off_fake_999"},
    )

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_select_flight_offer_rejects_unknown_conversation(client):
    response = client.post(
        f"/agent/conversations/{uuid4()}/select-offer",
        json={"offer_id": "off_test_001"},
    )

    assert response.status_code == 404


def test_select_flight_offer_rejects_missing_search_results(client, db_session):
    conversation = AgentConversation(messages=[])

    db_session.add(conversation)
    db_session.commit()

    response = client.post(
        f"/agent/conversations/{conversation.id}/select-offer",
        json={"offer_id": "off_test_001"},
    )

    assert response.status_code == 409


def test_select_flight_offer_rejects_wrong_provider(client, db_session):
    conversation = AgentConversation(
        messages=[],
        flight_search_results={
            "provider": "another_provider",
            "offers": [
                {"offer_id": "off_test_001"},
            ],
        },
    )

    db_session.add(conversation)
    db_session.commit()

    response = client.post(
        f"/agent/conversations/{conversation.id}/select-offer",
        json={"offer_id": "off_test_001"},
    )

    assert response.status_code == 409


@pytest.mark.parametrize("new_offers", [[], [{"offer_id": "off_new_001"}]])
def test_new_flight_search_clears_previous_selection(
    client, db_session, monkeypatch, new_offers
):
    conversation = AgentConversation(
        messages=[],
        selected_offer_id="off_old_001",
        flight_search_results={
            "provider": "duffel_test",
            "offers": [{"offer_id": "off_old_001"}],
        },
    )
    db_session.add(conversation)
    db_session.commit()

    class FakeAgent:
        def __init__(self):
            self.history = []
            self.flight_search_results = {
                "provider": "duffel_test",
                "offers": new_offers,
            }
            self.new_flight_search_performed = True

        def chat(
            self,
            message,
            conversation_history=None,
            previous_flight_search_results=None,
        ):
            self.history = conversation_history or []
            return "New flight search completed."

    monkeypatch.setattr(agent_router, "AirlineAgent", FakeAgent)

    response = client.post(
        "/agent/chat",
        json={
            "message": "Search flights from KHI to IST.",
            "conversation_id": str(conversation.id),
        },
    )

    assert response.status_code == 200
    assert response.json()["new_flight_search"] is True

    db_session.refresh(conversation)

    assert conversation.selected_offer_id is None
    assert conversation.flight_search_results["offers"] == new_offers


def test_follow_up_preserves_previous_selection(
    client, db_session, monkeypatch
):
    conversation = AgentConversation(
        messages=[],
        selected_offer_id="off_test_001",
        flight_search_results={
            "provider": "duffel_test",
            "offers": [{"offer_id": "off_test_001"}],
        },
    )
    db_session.add(conversation)
    db_session.commit()

    class FakeAgent:
        def __init__(self):
            self.history = []
            self.flight_search_results = None
            self.new_flight_search_performed = False

        def chat(
            self,
            message,
            conversation_history=None,
            previous_flight_search_results=None,
        ):
            self.history = conversation_history or []
            self.flight_search_results = previous_flight_search_results
            return "Here are more details."

    monkeypatch.setattr(agent_router, "AirlineAgent", FakeAgent)

    response = client.post(
        "/agent/chat",
        json={
            "message": "Explain my selected flight.",
            "conversation_id": str(conversation.id),
        },
    )

    assert response.status_code == 200

    db_session.refresh(conversation)

    assert conversation.selected_offer_id == "off_test_001"


def create_approval_ready_conversation(db_session):
    conversation = AgentConversation(
        messages=[],
        selected_offer_id="off_test_approval_001",
        flight_search_results={
            "provider": "duffel_test",
            "offers": [
                {
                    "offer_id": "off_test_approval_001",
                    "passenger_ids": ["pas_test_001"],
                    "price": "250.00",
                    "currency": "EUR",
                    "hold_eligible": True,
                    "requires_instant_payment": False,
                    "payment_required_by": None,
                }
            ],
        },
    )

    db_session.add(conversation)
    db_session.flush()

    draft = AgentPassengerDraft(
        conversation_id=conversation.id,
        provider_passenger_id="pas_test_001",
        given_name="Test",
        family_name="Passenger",
        born_on="1995-05-15",
        title="mr",
        gender="male",
        email="test@example.com",
        phone_number="+923001234567",
    )

    db_session.add(draft)
    db_session.commit()
    db_session.refresh(conversation)

    return conversation


def test_approve_booking_successfully(client, db_session, monkeypatch):
    conversation = create_approval_ready_conversation(db_session)
    calls = []

    class FakeDuffelClient:
        def __init__(self):
            self.calls = []

        def create_order(self, offer_id, passengers, metadata=None):
            calls.append((offer_id, passengers, metadata))

            return {
                "id": "ord_test_001",
                "booking_reference": "TEST123",
                "total_currency": "EUR",
                "total_amount": "250.00",
                "live_mode": False,
            }

    monkeypatch.setattr(
        agent_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/agent/conversations/{conversation.id}/approve-booking",
        json={"confirm": True},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["provider_reference"] == "TEST123"
    assert data["status"] == "created"
    assert data["currency"] == "EUR"
    assert data["total_amount"] == "250.00"
    assert data["live_mode"] is False

    assert len(calls) == 1
    assert calls[0][0] == "off_test_approval_001"
    assert calls[0][1][0]["id"] == "pas_test_001"

    # Verify local booking ID is sent to Duffel as metadata.
    assert calls[0][2] == {
        "local_booking_id": data["booking_id"],
    }

    booking = db_session.get(Booking, data["booking_id"])

    assert booking is not None
    assert booking.provider == "duffel_test"
    assert booking.status == "created"

    passengers = db_session.scalars(
        select(Passenger).where(
            Passenger.booking_id == booking.id
        )
    ).all()

    assert len(passengers) == 1
    assert passengers[0].given_name == "Test"

    db_session.refresh(conversation)
    assert conversation.booking_id == booking.id


def test_approve_booking_does_not_create_duplicate_order(
    client, db_session, monkeypatch
):
    existing_booking = Booking(
        customer_id=None,
        provider="duffel_test",
        provider_reference="EXISTING123",
        offer_id="off_test_approval_001",
        status="created",
        currency="EUR",
        total_amount="250.00",
        live_mode=False,
        provider_payload={"id": "ord_existing_001"},
    )

    db_session.add(existing_booking)
    db_session.flush()

    conversation = AgentConversation(
        messages=[],
        booking_id=existing_booking.id,
    )

    db_session.add(conversation)
    db_session.commit()
    db_session.refresh(conversation)

    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            raise AssertionError("Duffel must not be called again.")

    monkeypatch.setattr(
        agent_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/agent/conversations/{conversation.id}/approve-booking",
        json={"confirm": True},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["provider_reference"] == "EXISTING123"
    assert data["status"] == "created"
    assert "already been created" in data["message"]



def test_approve_booking_handles_duffel_failure(
    client, db_session, monkeypatch
):
    conversation = create_approval_ready_conversation(db_session)

    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            raise HTTPException(
                status_code=502,
                detail="Duffel test failure.",
            )

    monkeypatch.setattr(
        agent_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/agent/conversations/{conversation.id}/approve-booking",
        json={"confirm": True},
    )

    assert response.status_code == 502

    booking = db_session.scalar(
        select(Booking).where(
            Booking.offer_id == "off_test_approval_001"
        )
    )

    # Booking intent must survive provider failure.
    assert booking is not None
    assert booking.status == "created"
    assert booking.provider == "duffel_test"
    assert booking.provider_reference is None
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )

    # Conversation must remain linked to the preserved intent.
    db_session.refresh(conversation)
    assert conversation.booking_id == booking.id

    # Passenger information must also be preserved.
    assert len(booking.passengers) == 1
        # Recover the existing Agent booking through the shared endpoint.
    class FakeRecoveryDuffelClient:
        def list_orders(self, offer_id):
            assert offer_id == booking.offer_id

            return [
                {
                    "id": "ord_agent_recovery_001",
                    "offer_id": booking.offer_id,
                    "booking_reference": "AGENTREC123",
                    "total_currency": "EUR",
                    "total_amount": "325.00",
                    "live_mode": False,
                    "type": "hold",
                    "metadata": {
                        "local_booking_id": str(booking.id),
                    },
                }
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeRecoveryDuffelClient,
    )

    recovery_response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert recovery_response.status_code == 200

    recovery_data = recovery_response.json()

    assert recovery_data["recovery_status"] == "recovered"
    assert recovery_data["provider_order_id"] == (
        "ord_agent_recovery_001"
    )

    db_session.refresh(booking)

    assert booking.provider_payload["recovery_state"] == "completed"
    assert booking.provider_payload["id"] == "ord_agent_recovery_001"
    assert booking.provider_reference == "AGENTREC123"

    db_session.refresh(conversation)
    assert conversation.booking_id == booking.id

def test_approve_booking_requires_explicit_confirmation(client):
    response = client.post(
        f"/agent/conversations/{uuid4()}/approve-booking",
        json={},
    )

    assert response.status_code == 422


def test_approve_booking_does_not_retry_after_unknown_outcome(
    client, db_session, monkeypatch
):
    conversation = create_approval_ready_conversation(db_session)

    class FakeDuffelClient:
        calls = 0

        def create_order(self, offer_id, passengers, metadata=None):
            self.calls += 1
            raise HTTPException(
                status_code=502,
                detail="Duffel test failure.",
            )

    fake_client = FakeDuffelClient()

    monkeypatch.setattr(
        agent_router,
        "DuffelClient",
        lambda: fake_client,
    )

    url = (
        f"/agent/conversations/{conversation.id}"
        "/approve-booking"
    )
    payload = {"confirm": True}

    first_response = client.post(url, json=payload)
    assert first_response.status_code == 502
    assert fake_client.calls == 1

    second_response = client.post(url, json=payload)

    # Existing uncertain intent must block another provider request.
    assert second_response.status_code == 409
    assert fake_client.calls == 1

    bookings = db_session.scalars(
        select(Booking).where(
            Booking.offer_id == "off_test_approval_001"
        )
    ).all()

    assert len(bookings) == 1
    assert bookings[0].provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )


def test_approve_booking_retries_after_definite_phone_rejection(
    client, db_session, monkeypatch
):
    conversation = create_approval_ready_conversation(db_session)

    class FakeDuffelClient:
        calls = []

        def create_order(self, offer_id, passengers, metadata=None):
            self.calls.append({
                "offer_id": offer_id,
                "passengers": passengers,
                "metadata": metadata,
            })

            if len(self.calls) == 1:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "invalid_phone_number",
                        "message": "Invalid passenger phone number.",
                    },
                )

            return {
                "id": "ord_corrected_phone_001",
                "booking_reference": "PHONE123",
                "total_currency": "EUR",
                "total_amount": "250.00",
                "live_mode": False,
            }

    fake_client = FakeDuffelClient()

    monkeypatch.setattr(
        agent_router,
        "DuffelClient",
        lambda: fake_client,
    )

    approval_url = (
        f"/agent/conversations/{conversation.id}/approve-booking"
    )

    # First attempt: Duffel definitely rejects the phone number.
    first_response = client.post(
        approval_url,
        json={"confirm": True},
    )

    assert first_response.status_code == 422
    assert len(fake_client.calls) == 1

    db_session.refresh(conversation)

    original_booking_id = conversation.booking_id
    assert original_booking_id is not None

    booking = db_session.get(Booking, original_booking_id)

    assert booking is not None
    assert booking.provider_payload["recovery_state"] == (
        "creation_rejected"
    )

    # Correct the passenger phone through the actual API endpoint.
    passenger_response = client.post(
        f"/agent/conversations/{conversation.id}/passengers",
        json={
            "passengers": [
                {
                    "given_name": "Test",
                    "family_name": "Passenger",
                    "born_on": "1995-05-15",
                    "title": "mr",
                    "gender": "male",
                    "email": "test@example.com",
                    "phone_number": "+923111234567",
                }
            ]
        },
    )

    assert passenger_response.status_code == 200

    # Second attempt: reuse the same booking intent.
    second_response = client.post(
        approval_url,
        json={"confirm": True},
    )

    assert second_response.status_code == 200

    second_data = second_response.json()

    assert str(second_data["booking_id"]) == str(original_booking_id)
    assert second_data["provider_reference"] == "PHONE123"
    assert len(fake_client.calls) == 2

    # Verify the corrected phone reached Duffel.
    assert fake_client.calls[1]["passengers"][0]["phone_number"] == (
        "+923111234567"
    )

    # Both attempts must use the same local booking ID in metadata.
    assert fake_client.calls[0]["metadata"] == {
        "local_booking_id": str(original_booking_id),
    }
    assert fake_client.calls[1]["metadata"] == {
        "local_booking_id": str(original_booking_id),
    }

    # Verify there is still exactly one local booking.
    bookings = db_session.scalars(
        select(Booking).where(
            Booking.offer_id == "off_test_approval_001"
        )
    ).all()

    assert len(bookings) == 1
    assert bookings[0].id == original_booking_id

    db_session.refresh(booking)

    assert booking.provider_payload["recovery_state"] == "completed"
    assert booking.provider_reference == "PHONE123"

    assert len(booking.passengers) == 1
    assert booking.passengers[0].phone_number == "+923111234567"
