
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.services.reconciliation import reconcile_booking_data


def make_booking(**overrides):
    data = {
        "id": uuid4(),
        "provider_payload": {"id": "ord_test_123"},
        "provider_reference": "REF123",
        "currency": "USD",
        "total_amount": Decimal("450.00"),
        "live_mode": False,
        "status": "created",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def make_provider_order(**overrides):
    data = {
        "id": "ord_test_123",
        "booking_reference": "REF123",
        "total_currency": "USD",
        "total_amount": "450.00",
        "live_mode": False,
        "type": "hold",
    }
    data.update(overrides)
    return data


def test_matching_booking_returns_matched():
    booking = make_booking()
    provider_order = make_provider_order()

    result = reconcile_booking_data(booking, provider_order)

    assert result["reconciliation_status"] == "matched"
    assert result["mismatches"] == []
    assert result["read_only"] is True


def test_amount_mismatch_is_detected():
    booking = make_booking()
    provider_order = make_provider_order(total_amount="500.00")

    result = reconcile_booking_data(booking, provider_order)

    assert result["reconciliation_status"] == "mismatch"
    assert "amount_mismatch" in result["mismatches"]


def test_order_id_mismatch_is_detected():
    booking = make_booking()
    provider_order = make_provider_order(id="ord_different")

    result = reconcile_booking_data(booking, provider_order)

    assert result["reconciliation_status"] == "mismatch"
    assert "order_id_mismatch" in result["mismatches"]


def test_missing_order_id_is_detected():
    booking = make_booking(
        provider_payload={}
    )
    provider_order = make_provider_order(id=None)

    result = reconcile_booking_data(booking, provider_order)

    assert result["reconciliation_status"] == "mismatch"
    assert "missing_order_id" in result["mismatches"]


def test_currency_and_live_mode_mismatches_are_detected():
    booking = make_booking()
    provider_order = make_provider_order(
        total_currency="EUR",
        live_mode=True,
    )

    result = reconcile_booking_data(booking, provider_order)

    assert result["reconciliation_status"] == "mismatch"
    assert "currency_mismatch" in result["mismatches"]
    assert "live_mode_mismatch" in result["mismatches"]


def test_unexpected_order_type_is_detected():
    booking = make_booking()
    provider_order = make_provider_order(type="instant")

    result = reconcile_booking_data(booking, provider_order)

    assert result["reconciliation_status"] == "mismatch"
    assert "unexpected_order_type" in result["mismatches"]


def test_reconciliation_does_not_modify_local_booking():
    booking = make_booking()
    original_status = booking.status
    original_payload = booking.provider_payload.copy()

    reconcile_booking_data(
        booking,
        make_provider_order(total_amount="999.00"),
    )

    assert booking.status == original_status
    assert booking.provider_payload == original_payload
