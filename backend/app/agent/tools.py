
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas import AgentFlightSearchRequest
from app.services.duffel import DuffelClient


def search_flights_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Search Duffel Test Mode and return structured flight summaries."""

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

    def price_key(offer: dict[str, Any]) -> Decimal:
        try:
            return Decimal(str(offer.get("total_amount", "Infinity")))
        except (InvalidOperation, ValueError):
            return Decimal("Infinity")

    sorted_offers = sorted(raw_offers, key=price_key)
    selected_offers = sorted_offers[:search_request.result_limit]

    summaries = []

    for offer in selected_offers:
        passenger_ids = [
            passenger["id"]
            for passenger in offer.get("passengers", [])
            if isinstance(passenger, dict) and passenger.get("id")
        ]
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
            "segments": segments,
            "stops": max(len(segments) - 1, 0),
        })

    return {
    "provider": "duffel_test",
    "total_offers_found": len(raw_offers),
    "offers_returned": len(summaries),
    "requested_result_limit": search_request.result_limit,
    "offers": summaries,
    "note": (
        f"Only the {search_request.result_limit} cheapest offers "
        "are returned. Prices and availability may change."
    ),
}
