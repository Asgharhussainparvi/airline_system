from datetime import UTC, datetime
from io import BytesIO
from xml.sax.saxutils import escape

from app.models import Booking


def itinerary_segments(order: dict) -> list[dict]:
    segments = []
    for flight_slice in order.get("slices") or []:
        for segment in flight_slice.get("segments") or []:
            carrier = segment.get("marketing_carrier") or {}
            segments.append({
                "origin": (segment.get("origin") or {}).get("iata_code"),
                "destination": (segment.get("destination") or {}).get("iata_code"),
                "departing_at": segment.get("departing_at"),
                "arriving_at": segment.get("arriving_at"),
                "airline": carrier.get("name"),
                "airline_code": carrier.get("iata_code"),
                "flight_number": segment.get("marketing_carrier_flight_number"),
            })
    return segments


def first_departure(order: dict) -> datetime | None:
    slices = order.get("slices") or []
    first_slice = slices[0] if slices else {}
    segments = first_slice.get("segments") or []
    if not segments:
        return None
    segment = segments[0]
    try:
        departure = datetime.fromisoformat(segment.get("departing_at", ""))
        if departure.tzinfo is None:
            from zoneinfo import ZoneInfo
            zone = (segment.get("origin") or {}).get("time_zone")
            if not zone:
                return None
            departure = departure.replace(tzinfo=ZoneInfo(zone))
        return departure.astimezone(UTC)
    except (TypeError, ValueError, KeyError):
        return None


def ticket_identifiers(order: dict) -> list[str]:
    if order.get("live_mode") is not True or order.get("cancelled_at") or (
        order.get("payment_status") or {}
    ).get("awaiting_payment") is not False:
        return []
    return [
        str(item["unique_identifier"]) for item in order.get("documents") or []
        if item.get("type") == "electronic_ticket" and item.get("unique_identifier")
    ]


def itinerary_pdf(booking: Booking, order: dict) -> bytes:
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    numbers = ticket_identifiers(order)
    if numbers:
        title = "Electronic ticket and itinerary"
    elif not booking.live_mode:
        title = "Test itinerary"
    else:
        title = "Booking itinerary"

    lines = [
        f"Booking reference: {order.get('booking_reference') or booking.provider_reference}",
        f"Local booking: {booking.id}",
    ]
    if order.get("cancelled_at"):
        lines.append("Provider status: Cancelled")
    elif not numbers:
        lines.append("No electronic ticket is available for this itinerary.")
    else:
        lines.append("Provider ticket numbers: " + ", ".join(numbers))

    lines.extend(f"Passenger: {item.given_name} {item.family_name}" for item in booking.passengers)
    for segment in itinerary_segments(order):
        lines.append(
            f"{segment['origin']} to {segment['destination']} | "
            f"{segment['airline'] or ''} {segment['flight_number'] or ''} | "
            f"{segment['departing_at'] or ''} to {segment['arriving_at'] or ''} (airport local times)"
        )
    buffer = BytesIO()
    story = [Paragraph(title, styles["Title"])]
    for line in lines:
        story.extend([Paragraph(escape(line), styles["BodyText"]), Spacer(1, 8)])
    SimpleDocTemplate(buffer, title=title).build(story)
    return buffer.getvalue()
