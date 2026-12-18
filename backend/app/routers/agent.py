import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.orchestrator import AirlineAgent
from app.agent.tools import is_hold_eligible
from app.db import get_db
from app.models import AgentConversation, AgentPassengerDraft, Booking, Passenger
from app.schemas import (
    AgentBookingApprovalRequest,
    AgentChatRequest,
    AgentChatResponse,
    AgentFlightOfferRead,
    AgentOfferSelectionRequest,
    AgentOfferSelectionResponse,
    AgentPassengerDetailsRequest,
)
from app.routers.auth import limit
from app.security import Principal, require
from app.services.booking_events import record_hold
from app.services.duffel import DuffelClient

def conversation_query(conversation_id: UUID, principal: Principal):
    return select(AgentConversation).where(
        AgentConversation.id == conversation_id, AgentConversation.owner_id == principal.id,
    )


router = APIRouter(prefix="/agent", tags=["AI Agent"])
logger = logging.getLogger(__name__)

def public_offers(results: dict) -> list[AgentFlightOfferRead]:
    return [
        AgentFlightOfferRead.model_validate({
            **offer, "passenger_count": len(offer.get("passenger_ids") or []),
        })
        for offer in results.get("offers", [])
        if isinstance(offer, dict) and offer.get("offer_id")
    ]


@router.get("/conversations")
def conversations(
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
    offset: int = Query(0, ge=0),
):
    rows = db.execute(select(AgentConversation.id, AgentConversation.updated_at)
        .where(AgentConversation.owner_id == principal.id)
        .order_by(AgentConversation.updated_at.desc(), AgentConversation.id).offset(offset).limit(30))
    return [{"id": conversation_id, "updated_at": updated_at} for conversation_id, updated_at in rows]


@router.get("/conversations/{conversation_id}")
def read_conversation(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
):
    conversation = db.scalar(conversation_query(conversation_id, principal))
    if conversation is None:
        raise HTTPException(404, "Conversation not found.")
    messages = []
    roles = {"user_input": "user", "model_output": "assistant"}
    for step in conversation.messages:
        role = roles.get(step.get("type"))
        if role is None:
            continue
        content = " ".join(
            part["text"] for part in step.get("content") or []
            if part.get("type") == "text" and isinstance(part.get("text"), str)
        )
        if content:
            messages.append({"role": role, "content": content})
    return {
        "messages": messages,
        "offers": public_offers(conversation.flight_search_results or {}),
        "selected_offer_id": conversation.selected_offer_id,
    }


@router.post("/chat", response_model=AgentChatResponse, dependencies=[Depends(require("flight.search"))])
def agent_chat(
    payload: AgentChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
) -> AgentChatResponse:
    """Process a message and persist its conversation state."""
    limit(request, db, "assistant", str(principal.id), maximum=30)

    if payload.conversation_id is None:
        conversation = AgentConversation(messages=[], owner_id=principal.id)
        db.add(conversation)
        db.flush()
    else:
        conversation = db.scalar(conversation_query(payload.conversation_id, principal))

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found.",
            )

    try:
        agent = AirlineAgent()

        response = agent.chat(
            payload.message,
            conversation_history=conversation.messages,
            previous_flight_search_results=conversation.flight_search_results,
        )

        conversation.messages = agent.history
        conversation.flight_search_results = agent.flight_search_results
        if agent.new_flight_search_performed:
            conversation.selected_offer_id = None

        db.commit()

        search_results = conversation.flight_search_results or {}

        return AgentChatResponse(
            response=response,
            conversation_id=conversation.id,
            provider=search_results.get("provider"),
            offers=public_offers(search_results),
        )

    except Exception:
        db.rollback()
        raise


@router.post(
    "/conversations/{conversation_id}/select-offer",
    response_model=AgentOfferSelectionResponse,
    dependencies=[Depends(require("booking.create"))],
)
def select_flight_offer(
    conversation_id: UUID,
    payload: AgentOfferSelectionRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
) -> AgentOfferSelectionResponse:
    conversation = db.scalar(conversation_query(conversation_id, principal).with_for_update())

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    search_results = conversation.flight_search_results

    if not isinstance(search_results, dict):
        raise HTTPException(
            status_code=409,
            detail="No flight search results are available in this conversation.",
        )

    if search_results.get("provider") != "duffel_test":
        raise HTTPException(
            status_code=409,
            detail="These flight results are not from Duffel Test Mode.",
        )

    offers = search_results.get("offers", [])

    selected_offer = next(
        (
            offer
            for offer in offers
            if offer.get("offer_id") == payload.offer_id
        ),
        None,
    )

    if selected_offer is None:
        raise HTTPException(
            status_code=404,
            detail="The requested offer was not found in the current search results.",
        )
    if not is_hold_eligible(selected_offer):
        raise HTTPException(
            status_code=409,
            detail=(
                "This offer is not confirmed as eligible for "
                "Duffel hold-order booking."
            ),
        )
    conversation.selected_offer_id = selected_offer["offer_id"]

    db.commit()

    return AgentOfferSelectionResponse(
        conversation_id=conversation.id,
        selected_offer_id=selected_offer["offer_id"],
        message="Flight offer selected successfully. No booking has been created.",
    )



@router.post("/conversations/{conversation_id}/passengers", dependencies=[Depends(require("booking.create"))])
def save_agent_passengers(
    conversation_id: UUID,
    payload: AgentPassengerDetailsRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
):
    conversation = db.scalar(conversation_query(conversation_id, principal).with_for_update())

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found.",
        )

    if not conversation.selected_offer_id:
        raise HTTPException(
            status_code=409,
            detail="Please select a flight offer before submitting passenger details.",
        )

    search_results = conversation.flight_search_results

    if not isinstance(search_results, dict) or search_results.get("provider") != "duffel_test":
        raise HTTPException(
            status_code=409,
            detail="Valid Duffel Test Mode flight results are not available.",
        )

    selected_offer = next(
        (
            offer
            for offer in search_results.get("offers", [])
            if offer.get("offer_id") == conversation.selected_offer_id
        ),
        None,
    )

    if selected_offer is None:
        raise HTTPException(
            status_code=409,
            detail="Selected flight offer is no longer available.",
        )

    provider_passenger_ids = selected_offer.get("passenger_ids", [])

    if len(payload.passengers) != len(provider_passenger_ids):
        raise HTTPException(
            status_code=422,
            detail=f"Passenger count must match the selected offer requirement ({len(provider_passenger_ids)}).",
        )

    if len(set(provider_passenger_ids)) != len(provider_passenger_ids):
        raise HTTPException(
            status_code=409,
            detail="Selected offer contains duplicate provider passenger IDs.",
        )

    try:
        existing_drafts = db.scalars(
            select(AgentPassengerDraft).where(
                AgentPassengerDraft.conversation_id == conversation_id
            )
        ).all()

        for draft in existing_drafts:
            db.delete(draft)
        # Delete existing drafts in the database before inserting replacements.
        db.flush()
        for passenger_data, provider_id in zip(
            payload.passengers,
            provider_passenger_ids,
        ):
            passenger = AgentPassengerDraft(
                conversation_id=conversation_id,
                provider_passenger_id=provider_id,
                **passenger_data.model_dump(),
            )
            db.add(passenger)

        db.commit()

        return {
            "conversation_id": conversation_id,
            "passengers_saved": len(payload.passengers),
            "message": "Passenger details saved. No booking has been created.",
        }

    except Exception:
        db.rollback()
        raise



@router.get("/conversations/{conversation_id}/booking-summary")
def get_agent_booking_summary(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
):
    conversation = db.scalar(conversation_query(conversation_id, principal).with_for_update())

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    if not conversation.selected_offer_id:
        raise HTTPException(
            status_code=409,
            detail="Please select a flight before viewing the booking summary.",
        )

    search_results = conversation.flight_search_results or {}

    selected_offer = next(
        (
            offer
            for offer in search_results.get("offers", [])
            if offer.get("offer_id") == conversation.selected_offer_id
        ),
        None,
    )

    if selected_offer is None:
        raise HTTPException(status_code=409, detail="Selected flight offer not found.")

    passengers = db.scalars(
        select(AgentPassengerDraft).where(
            AgentPassengerDraft.conversation_id == conversation_id
        )
    ).all()

    if not passengers:
        raise HTTPException(
            status_code=409,
            detail="Passenger details have not been submitted.",
        )

    return {
        "conversation_id": conversation_id,
        "offer": {
            "offer_id": selected_offer["offer_id"],
            "airline": selected_offer.get("airline"),
            "price": selected_offer.get("price"),
            "currency": selected_offer.get("currency"),
            "segments": selected_offer.get("segments", []),
            "stops": selected_offer.get("stops", 0),
        },
        "passengers": [
            {
                "given_name": passenger.given_name,
                "family_name": passenger.family_name,
                "born_on": passenger.born_on,
                "title": passenger.title,
                "gender": passenger.gender,
                "email": passenger.email,
                "phone_number": passenger.phone_number,
            }
            for passenger in passengers
        ],
        "message": "Review the flight and passenger details before approving the booking.",
    }



@router.post("/conversations/{conversation_id}/approve-booking", dependencies=[Depends(require("booking.create"))])
def approve_agent_booking(
    conversation_id: UUID,
    payload: AgentBookingApprovalRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require("assistant.use")),
):
    # Lock conversation to prevent concurrent duplicate orders.
    conversation = db.scalar(
        conversation_query(conversation_id, principal)
        .with_for_update()
    )

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    # Reuse an existing intent only after a definite provider rejection.
    booking = None

    if conversation.booking_id is not None:
        existing_booking = db.get(Booking, conversation.booking_id)

        if existing_booking is None:
            raise HTTPException(
                status_code=409,
                detail="Existing booking record could not be found.",
            )

        recovery_state = (
            existing_booking.provider_payload or {}
        ).get("recovery_state")

        if recovery_state in (
            "creation_pending",
            "creation_outcome_unknown",
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "A booking creation attempt is already recorded, "
                    "but its provider outcome is not confirmed. "
                    "Reconciliation is required before retrying."
                ),
            )

        if recovery_state == "creation_rejected":
            if (
                existing_booking.provider != "duffel_test"
                or existing_booking.offer_id != conversation.selected_offer_id
                or existing_booking.provider_reference is not None
                or existing_booking.live_mode
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Existing rejected booking cannot be safely retried.",
                )

            booking = existing_booking

        elif (
            recovery_state == "completed"
            or existing_booking.provider_reference is not None
        ):
            return {
                "booking_id": existing_booking.id,
                "provider_reference": existing_booking.provider_reference,
                "status": existing_booking.status,
                "message": (
                    "A booking has already been created for this conversation."
                ),
            }

        else:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Existing booking intent has an unrecognized state. "
                    "Manual review is required."
                ),
            )
    # Never create another provider order if an intent already exists.

    if not conversation.selected_offer_id:
        raise HTTPException(
            status_code=409,
            detail="Please select a flight before approving the booking.",
        )

    search_results = conversation.flight_search_results

    if (
        not isinstance(search_results, dict)
        or search_results.get("provider") != "duffel_test"
    ):
        raise HTTPException(
            status_code=409,
            detail="Valid Duffel Test Mode flight results are not available.",
        )

    selected_offer = next(
        (
            offer
            for offer in search_results.get("offers", [])
            if offer.get("offer_id") == conversation.selected_offer_id
        ),
        None,
    )

    if selected_offer is None:
        raise HTTPException(
            status_code=409,
            detail="Selected flight offer was not found.",
        )
    if not is_hold_eligible(selected_offer):
        raise HTTPException(
            status_code=409,
            detail=(
                "Booking cannot proceed because the selected offer "
                "is not confirmed as eligible for Duffel hold-order booking."
            ),
        )
    provider_ids = selected_offer.get("passenger_ids", [])

    if (
        not isinstance(provider_ids, list)
        or not provider_ids
        or any(not isinstance(item, str) or not item for item in provider_ids)
        or len(set(provider_ids)) != len(provider_ids)
    ):
        raise HTTPException(
            status_code=409,
            detail="Valid provider passenger IDs are not available.",
        )

    drafts = db.scalars(
        select(AgentPassengerDraft).where(
            AgentPassengerDraft.conversation_id == conversation_id
        )
    ).all()

    draft_ids = [draft.provider_passenger_id for draft in drafts]

    if len(drafts) != len(provider_ids) or set(draft_ids) != set(provider_ids):
        raise HTTPException(
            status_code=409,
            detail="Passenger details do not match the selected flight.",
        )

    # Build Duffel passenger payload using backend-resolved IDs.
    passenger_payload = []

    for draft in drafts:
        passenger_data = {
            "id": draft.provider_passenger_id,
            "given_name": draft.given_name,
            "family_name": draft.family_name,
            "born_on": draft.born_on,
            "email": draft.email,
            "phone_number": draft.phone_number,
        }

        if draft.title:
            passenger_data["title"] = draft.title

        if draft.gender:
            passenger_data["gender"] = draft.gender

        passenger_payload.append(passenger_data)


    # Step 1: Create a booking intent or reuse a definitely rejected one.
    passenger_records = [
        Passenger(
            provider_passenger_id=draft.provider_passenger_id,
            given_name=draft.given_name,
            family_name=draft.family_name,
            born_on=draft.born_on,
            title=draft.title,
            gender=draft.gender,
            email=draft.email,
            phone_number=draft.phone_number,
        )
        for draft in drafts
    ]

    if booking is None:
        booking = Booking(
            customer_id=principal.customer_id,
            provider="duffel_test",
            provider_reference=None,
            offer_id=conversation.selected_offer_id,
            status="created",
            currency=None,
            total_amount=None,
            live_mode=False,
            provider_payload={
                "recovery_state": "creation_pending",
            },
        )
        booking.passengers = passenger_records
        db.add(booking)

    else:
        # A definite rejection permits corrected passenger details
        # to replace the old records without creating a new booking.
        booking.passengers = passenger_records
        booking.provider_payload = {
            "recovery_state": "creation_pending",
        }

    db.flush()
    conversation.booking_id = booking.id

    # Persist before making the external provider request.
    db.commit()
    db.refresh(booking)

    # Step 2: Call Duffel only after the intent is saved.
    try:
        order = DuffelClient().create_order(
            conversation.selected_offer_id,
            passenger_payload,
            metadata={
                "local_booking_id": str(booking.id),
            },
        )
    except Exception as exc:
        logger.error(
            "Agent booking creation failed. exception_type=%s status_code=%s",
            type(exc).__name__,
            getattr(exc, "status_code", None),
        )

        db.rollback()
        saved_booking = db.get(Booking, booking.id)

        is_definite_validation_rejection = (
            isinstance(exc, HTTPException)
            and exc.status_code == 422
            and isinstance(exc.detail, dict)
        )

        if saved_booking is not None:
            if is_definite_validation_rejection:
                error_code = exc.detail.get(
                    "code",
                    "provider_validation_error",
                )

                saved_booking.provider_payload = {
                    "recovery_state": "creation_rejected",
                    "provider_error_code": error_code,
                }
                db.commit()

                if error_code == "invalid_phone_number":
                    message = (
                        "Duffel rejected the passenger phone number. "
                        "Please correct it using international format "
                        "and submit the booking again."
                    )
                else:
                    message = (
                        "Duffel rejected the booking request: "
                        f"{exc.detail.get('message', 'Validation error')}"
                    )

                raise HTTPException(
                    status_code=422,
                    detail=message,
                ) from exc

            saved_booking.provider_payload = {
                "recovery_state": "creation_outcome_unknown",
            }
            db.commit()

        raise HTTPException(
            status_code=502,
            detail=(
                "Booking creation outcome could not be confirmed. "
                "The booking intent has been preserved. "
                "Do not retry until reconciliation is completed."
            ),
        ) from exc

    order_id = order.get("id")

    if not order_id:
        booking.provider_payload = {
            "recovery_state": "creation_outcome_unknown",
        }
        db.commit()

        raise HTTPException(
            status_code=502,
            detail=(
                "Duffel did not return an order ID. "
                "The booking intent has been preserved for review."
            ),
        )

    # Step 3: Update the saved intent with the provider order.
    booking.provider_reference = (
        order.get("booking_reference") or order_id
    )
    booking.currency = order.get("total_currency")
    booking.total_amount = order.get("total_amount")
    booking.live_mode = bool(order.get("live_mode", False))
    booking.provider_payload = {
        **order,
        "recovery_state": "completed",
    }

    # If this commit fails, the previously committed intent remains.
    record_hold(db, principal, booking)
    db.commit()
    db.refresh(booking)

    return {
        "booking_id": booking.id,
        "provider_reference": booking.provider_reference,
        "status": booking.status,
        "currency": booking.currency,
        "total_amount": booking.total_amount,
        "live_mode": booking.live_mode,
        "message": (
            "Duffel Test Mode hold order created successfully. "
            "This is not a paid or ticketed booking."
        ),
    }
