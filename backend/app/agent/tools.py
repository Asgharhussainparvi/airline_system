
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas import AgentFlightSearchRequest
from app.services.duffel import DuffelClient


def is_hold_eligible(offer: dict[str, Any]) -> bool:
    """Return whether an offer is eligible for Duffel hold-order creation."""

    requirements = offer.get("payment_requirements")

    if isinstance(requirements, dict):
        requires_instant_payment = requirements.get(
            "requires_instant_payment"
        )
        payment_required_by = requirements.get("payment_required_by")
    else:
        # Validate the normalized offer saved in AgentConversation.
        if offer.get("hold_eligible") is not True:
            return False

        requires_instant_payment = offer.get(
            "requires_instant_payment"
        )
        payment_required_by = offer.get("payment_required_by")

    if requires_instant_payment is not False:
        return False

    if payment_required_by is None:
        return True

    if not isinstance(payment_required_by, str):
        return False

    try:
        deadline = datetime.fromisoformat(
            payment_required_by.replace("Z", "+00:00")
        )
    except ValueError:
        return False

    if deadline.tzinfo is None:
        return False

    return deadline > datetime.now(timezone.utc)


def matches_search(offer: dict[str, Any], search: AgentFlightSearchRequest) -> bool:
    slices = offer.get("slices")
    if not isinstance(slices, list) or len(slices) != 1 or not isinstance(slices[0], dict):
        return False
    segments = slices[0].get("segments")
    if not isinstance(segments, list) or not segments or not isinstance(segments[0], dict):
        return False
    departure = segments[0].get("departing_at")
    return (
        isinstance(departure, str)
        and departure[:10] == search.departure_date
        and (not search.nonstop_only or len(segments) == 1)
    )


def search_flights_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Search Duffel Test Mode and return hold-eligible flight summaries."""

    try:
        search_request = AgentFlightSearchRequest.model_validate(arguments)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Invalid flight search details.",
                "errors": exc.errors(include_input=False),
            },
        ) from exc

    client = DuffelClient()

    result = client.search(
        origin=search_request.origin,
        destination=search_request.destination,
        departure_date=search_request.departure_date,
        adults=search_request.adults,
        cabin_class=search_request.cabin_class,
    )

    raw_offers = result.get("offers", [])

    if not isinstance(raw_offers, list):
        raise HTTPException(
            status_code=502,
            detail="Duffel returned an invalid flight offers response.",
        )

    hold_eligible_offers = [
        offer
        for offer in raw_offers
        if isinstance(offer, dict) and matches_search(offer, search_request) and is_hold_eligible(offer)
    ]

    def price_key(offer: dict[str, Any]) -> Decimal:
        try:
            return Decimal(str(offer.get("total_amount", "Infinity")))
        except (InvalidOperation, ValueError):
            return Decimal("Infinity")

    sorted_offers = sorted(hold_eligible_offers, key=price_key)
    selected_offers = sorted_offers[:search_request.result_limit]

    summaries = []

    for offer in selected_offers:
        passenger_ids = [
            passenger["id"]
            for passenger in offer.get("passengers", [])
            if isinstance(passenger, dict) and passenger.get("id")
        ]

        requirements = offer["payment_requirements"]
        segments = []

        for slice_data in offer.get("slices", []):
            for segment in slice_data.get("segments", []):
                passenger_data = segment.get("passengers") or []
                baggage = (
                    passenger_data[0].get("baggages", [])
                    if passenger_data else []
                )

                segments.append({
                    "marketing_airline": (
                        segment.get("marketing_carrier", {}).get("name")
                    ),
                    "operating_airline": (
                        segment.get("operating_carrier", {}).get("name")
                    ),
                    "flight_number": (
                        segment.get("marketing_carrier_flight_number")
                    ),
                    "origin": segment.get("origin", {}).get("iata_code"),
                    "destination": (
                        segment.get("destination", {}).get("iata_code")
                    ),
                    "departure": segment.get("departing_at"),
                    "arrival": segment.get("arriving_at"),
                    "duration": segment.get("duration"),
                    "baggage": baggage,
                    "passenger_ids": passenger_ids,
                })

        summaries.append({
            "offer_id": offer.get("id"),
            "passenger_ids": passenger_ids,
            "airline": offer.get("owner", {}).get("name"),
            "price": offer.get("total_amount"),
            "currency": offer.get("total_currency"),
            "live_mode": offer.get("live_mode"),
            "hold_eligible": True,
            "requires_instant_payment": False,
            "payment_required_by": requirements.get("payment_required_by"),
            "segments": segments,
            "stops": max(len(segments) - 1, 0),
        })

    if not hold_eligible_offers:
        note = (
            "Duffel returned no offers confirmed as eligible for "
            "the hold-order booking workflow. No booking can be created "
            "from these results."
        )
    else:
        note = (
            f"Only the {search_request.result_limit} cheapest "
            "hold-eligible offers are returned. Prices and availability "
            "may change."
        )

    return {
        "provider": "duffel_test",
        "total_offers_found": len(raw_offers),
        "hold_eligible_offers_found": len(hold_eligible_offers),
        "offers_returned": len(summaries),
        "requested_result_limit": search_request.result_limit,
        "nonstop_only": search_request.nonstop_only,
        "offers": summaries,
        "note": note,
    }
