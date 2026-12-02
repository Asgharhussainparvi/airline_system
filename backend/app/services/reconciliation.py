
from decimal import Decimal, InvalidOperation
from typing import Any


def reconcile_booking_data(
    local_booking: Any,
    provider_order: dict[str, Any],
) -> dict[str, Any]:
    """
    Compare a local booking with its retrieved Duffel order.
    This function is read-only and never changes booking status.
    """
    mismatches = []

    local_payload = local_booking.provider_payload or {}
    local_order_id = local_payload.get("id")
    provider_order_id = provider_order.get("id")

    if not local_order_id or not provider_order_id:
        mismatches.append("missing_order_id")
    elif local_order_id != provider_order_id:
        mismatches.append("order_id_mismatch")

    provider_reference = (
        provider_order.get("booking_reference")
        or provider_order_id
    )

    if local_booking.provider_reference != provider_reference:
        mismatches.append("booking_reference_mismatch")

    local_currency = local_booking.currency
    provider_currency = provider_order.get("total_currency")

    if local_currency != provider_currency:
        mismatches.append("currency_mismatch")

    local_amount = local_booking.total_amount
    provider_amount = provider_order.get("total_amount")

    try:
        if (
            local_amount is None
            or provider_amount is None
            or Decimal(str(local_amount)) != Decimal(str(provider_amount))
        ):
            mismatches.append("amount_mismatch")
    except (InvalidOperation, ValueError):
        mismatches.append("invalid_amount")

    local_live_mode = bool(local_booking.live_mode)
    provider_live_mode = provider_order.get("live_mode")

    if provider_live_mode is None:
        mismatches.append("missing_live_mode")
    elif local_live_mode != bool(provider_live_mode):
        mismatches.append("live_mode_mismatch")

    if provider_order.get("type") != "hold":
        mismatches.append("unexpected_order_type")

    return {
        "reconciliation_status": (
            "matched" if not mismatches else "mismatch"
        ),
        "booking_id": str(local_booking.id),
        "provider_order_id": provider_order_id,
        "mismatches": mismatches,
        "local_booking_status": local_booking.status,
        "provider_order_type": provider_order.get("type"),
        "message": (
            "Local booking matches the Duffel Test Mode order."
            if not mismatches
            else "Booking data differs from the provider order. Review required."
        ),
        "read_only": True,
    }
