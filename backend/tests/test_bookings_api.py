
from sqlalchemy import select

from app.models import Booking, Passenger
from app.routers import bookings as bookings_router

from decimal import Decimal
from fastapi import HTTPException

def valid_booking_payload():
    return {
        "offer_id": "off_test_legacy_001",
        "passengers": [
            {
                "provider_passenger_id": "pas_test_001",
                "given_name": "Test",
                "family_name": "Passenger",
                "born_on": "1995-05-15",
                "title": "mr",
                "gender": "male",
                "email": "test@example.com",
                "phone_number": "+923001234567",
            }
        ],
    }


def test_create_booking_successfully(client, db_session, monkeypatch):
    metadata_calls = []
    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            metadata_calls.append(metadata)
            assert offer_id == "off_test_legacy_001"
            assert passengers[0]["id"] == "pas_test_001"
            assert metadata is not None
            assert metadata["local_booking_id"]
            return {
                "id": "ord_test_legacy_001",
                "booking_reference": "LEGACY123",
                "total_currency": "EUR",
                "total_amount": "250.00",
                "live_mode": False,
            }

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        "/bookings",
        json=valid_booking_payload(),
    )

    assert response.status_code == 201

    data = response.json()
    assert metadata_calls[0]["local_booking_id"] == data["id"]
    assert data["provider"] == "duffel_test"
    assert data["provider_reference"] == "LEGACY123"
    assert data["status"] == "created"
    assert data["currency"] == "EUR"
    assert data["total_amount"] == "250.00"
    assert data["live_mode"] is False
    assert len(data["passengers"]) == 1
    assert data["passengers"][0]["given_name"] == "Test"

    booking = db_session.get(Booking, data["id"])

    assert booking is not None
    assert booking.status == "created"
    assert booking.provider_payload["recovery_state"] == "completed"
    assert booking.provider_payload["id"] == "ord_test_legacy_001"
    passengers = db_session.scalars(
        select(Passenger).where(
            Passenger.booking_id == booking.id
        )
    ).all()

    assert len(passengers) == 1



def test_create_booking_reuses_completed_idempotent_request(
    client, monkeypatch
):
    calls = []

    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            calls.append(offer_id)
            return {
                "id": "ord_idempotent_001",
                "booking_reference": "IDEMP001",
                "total_currency": "EUR",
                "total_amount": "250.00",
                "live_mode": False,
            }

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    headers = {"Idempotency-Key": "booking-request-001"}
    payload = valid_booking_payload()

    first = client.post(
        "/bookings",
        json=payload,
        headers=headers,
    )
    second = client.post(
        "/bookings",
        json=payload,
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert len(calls) == 1


def test_create_booking_rejects_reused_key_with_different_payload(
    client, monkeypatch
):
    calls = []

    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            calls.append(offer_id)
            return {
                "id": "ord_idempotent_002",
                "booking_reference": "IDEMP002",
                "total_currency": "EUR",
                "total_amount": "250.00",
                "live_mode": False,
            }

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    headers = {"Idempotency-Key": "booking-request-002"}

    first = client.post(
        "/bookings",
        json=valid_booking_payload(),
        headers=headers,
    )

    changed_payload = valid_booking_payload()
    changed_payload["offer_id"] = "off_different_offer"

    second = client.post(
        "/bookings",
        json=changed_payload,
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert "different request" in second.json()["detail"]
    assert len(calls) == 1


def test_create_booking_does_not_retry_unknown_idempotent_request(
    client, monkeypatch
):
    calls = []

    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            calls.append(offer_id)
            raise HTTPException(
                status_code=502,
                detail="Duffel test failure.",
            )

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    headers = {"Idempotency-Key": "booking-request-003"}
    payload = valid_booking_payload()

    first = client.post(
        "/bookings",
        json=payload,
        headers=headers,
    )

    second = client.post(
        "/bookings",
        json=payload,
        headers=headers,
    )

    assert first.status_code == 502
    assert second.status_code == 409
    assert "Do not create another order" in second.json()["detail"]
    assert len(calls) == 1


def test_create_booking_persists_and_replays_definite_duffel_rejection(client, db_session, monkeypatch):
    calls = []

    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            calls.append(offer_id)
            raise HTTPException(422, "Duffel rejected the passenger details.")

    monkeypatch.setattr(bookings_router, "DuffelClient", FakeDuffelClient)
    headers = {"Idempotency-Key": "booking-request-rejected"}
    payload = valid_booking_payload()
    first = client.post("/bookings", json=payload, headers=headers)
    replay = client.post("/bookings", json=payload, headers=headers)

    assert first.status_code == replay.status_code == 422
    assert first.json() == replay.json() == {"detail": "Duffel rejected the passenger details."}
    assert calls == [payload["offer_id"]]
    booking = db_session.scalar(select(Booking).where(Booking.idempotency_key == headers["Idempotency-Key"]))
    assert booking.status == "failed"
    assert booking.provider_payload["recovery_state"] == "creation_rejected"


def test_create_booking_handles_duffel_failure(
    client, db_session, monkeypatch
):
    class FakeDuffelClient:
        def create_order(self, offer_id, passengers, metadata=None):
            from fastapi import HTTPException

            raise HTTPException(
                status_code=502,
                detail="Duffel test failure.",
            )

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        "/bookings",
        json=valid_booking_payload(),
    )

    assert response.status_code == 502

    booking = db_session.scalar(
        select(Booking).where(
            Booking.offer_id == "off_test_legacy_001"
        )
    )

    assert booking is not None
    assert booking.status == "created"
    assert booking.provider == "duffel_test"
    assert booking.provider_reference is None
    assert booking.provider_payload == {
        "recovery_state": "creation_outcome_unknown"
    }

def test_create_booking_rejects_unknown_customer(
    client, monkeypatch
):
    from uuid import uuid4

    def unexpected_duffel_call(*args, **kwargs):
        raise AssertionError("Duffel must not be called.")

    monkeypatch.setattr(
        bookings_router.DuffelClient,
        "create_order",
        unexpected_duffel_call,
    )

    payload = valid_booking_payload()
    payload["customer_id"] = str(uuid4())

    response = client.post("/bookings", json=payload)

    assert response.status_code == 404
    assert response.json()["detail"] == "Customer not found."


def create_reconciliation_booking(db_session, **overrides):
    data = {
        "customer_id": None,
        "provider": "duffel_test",
        "provider_reference": "RECON123",
        "offer_id": "off_recon_test_001",
        "status": "created",
        "currency": "USD",
        "total_amount": Decimal("450.00"),
        "live_mode": False,
        "provider_payload": {"id": "ord_recon_test_001"},
    }
    data.update(overrides)

    booking = Booking(**data)
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(booking)
    return booking


def valid_provider_order(**overrides):
    data = {
        "id": "ord_recon_test_001",
        "booking_reference": "RECON123",
        "total_currency": "USD",
        "total_amount": "450.00",
        "live_mode": False,
        "type": "hold",
    }
    data.update(overrides)
    return data


def test_reconcile_booking_returns_matched(
    client, db_session, monkeypatch
):
    booking = create_reconciliation_booking(db_session)

    class FakeDuffelClient:
        def get_order(self, order_id):
            assert order_id == "ord_recon_test_001"
            return valid_provider_order()

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.get(
        f"/bookings/{booking.id}/reconcile"
    )

    assert response.status_code == 200

    data = response.json()
    assert data["reconciliation_status"] == "matched"
    assert data["mismatches"] == []
    assert data["read_only"] is True

    db_session.refresh(booking)
    assert booking.status == "created"


def test_reconcile_booking_detects_amount_mismatch(
    client, db_session, monkeypatch
):
    booking = create_reconciliation_booking(db_session)

    class FakeDuffelClient:
        def get_order(self, order_id):
            return valid_provider_order(total_amount="999.00")

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.get(
        f"/bookings/{booking.id}/reconcile"
    )

    assert response.status_code == 200
    data = response.json()

    assert data["reconciliation_status"] == "mismatch"
    assert "amount_mismatch" in data["mismatches"]


def test_reconcile_booking_handles_provider_order_not_found(
    client, db_session, monkeypatch
):
    booking = create_reconciliation_booking(db_session)

    class FakeDuffelClient:
        def get_order(self, order_id):
            raise HTTPException(
                status_code=404,
                detail="Duffel resource not found.",
            )

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.get(
        f"/bookings/{booking.id}/reconcile"
    )

    assert response.status_code == 200
    data = response.json()

    assert data["reconciliation_status"] == "provider_not_found"
    assert data["provider_order_id"] == "ord_recon_test_001"
    assert data["read_only"] is True


def test_reconcile_booking_returns_404_for_missing_local_booking(
    client,
):
    from uuid import uuid4

    response = client.get(
        f"/bookings/{uuid4()}/reconcile"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Booking not found."


def test_reconcile_booking_rejects_unsupported_provider(
    client, db_session
):
    booking = create_reconciliation_booking(
        db_session,
        provider="another_provider",
    )

    response = client.get(
        f"/bookings/{booking.id}/reconcile"
    )

    assert response.status_code == 409


def test_reconcile_booking_rejects_live_mode(
    client, db_session
):
    booking = create_reconciliation_booking(
        db_session,
        live_mode=True,
    )

    response = client.get(
        f"/bookings/{booking.id}/reconcile"
    )

    assert response.status_code == 409



def create_recovery_booking(db_session, **overrides):
    data = {
        "customer_id": None,
        "provider": "duffel_test",
        "provider_reference": None,
        "offer_id": "off_recovery_test_001",
        "status": "created",
        "currency": None,
        "total_amount": None,
        "live_mode": False,
        "provider_payload": {
            "recovery_state": "creation_outcome_unknown"
        },
    }
    data.update(overrides)

    booking = Booking(**data)
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(booking)
    return booking


def valid_recovery_order(local_booking_id, **overrides):
    data = {
        "offer_id": "off_recovery_test_001",
        "id": "ord_recovery_test_001",
        "booking_reference": "RECOVER123",
        "total_currency": "EUR",
        "total_amount": "325.00",
        "live_mode": False,
        "type": "hold",
        "metadata": {
            "local_booking_id": str(local_booking_id)
        },
    }
    data.update(overrides)
    return data


def test_recover_booking_successfully(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            assert offer_id == booking.offer_id
            return [
                valid_recovery_order(booking.id)
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200

    data = response.json()
    assert data["recovery_status"] == "recovered"
    assert data["provider_order_id"] == "ord_recovery_test_001"
    assert data["booking"]["provider_reference"] == "RECOVER123"
    assert data["booking"]["status"] == "created"

    db_session.refresh(booking)

    assert booking.provider_payload["recovery_state"] == "completed"
    assert booking.provider_payload["id"] == "ord_recovery_test_001"
    assert booking.currency == "EUR"
    assert booking.total_amount == "325.00"
    assert booking.live_mode is False


def test_recover_booking_when_no_matching_order_exists(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            return [
                valid_recovery_order("different-local-booking")
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200
    assert response.json()["recovery_status"] == "not_found"

    db_session.refresh(booking)
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )
    assert booking.provider_reference is None


def test_recover_booking_rejects_multiple_matching_orders(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            return [
                valid_recovery_order(booking.id),
                valid_recovery_order(
                    booking.id,
                    id="ord_recovery_test_002",
                ),
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200
    assert response.json()["recovery_status"] == "ambiguous"
    assert response.json()["matching_orders"] == 2

    db_session.refresh(booking)
    assert booking.provider_reference is None
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )


def test_recover_booking_rejects_invalid_matching_order(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            return [
                valid_recovery_order(
                    booking.id,
                    type="instant",
                )
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200
    assert response.json()["recovery_status"] == "invalid_match"

    db_session.refresh(booking)
    assert booking.provider_reference is None
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )


def test_recover_booking_rejects_completed_booking(
    client, db_session
):
    booking = create_recovery_booking(
        db_session,
        provider_reference="ALREADY123",
        provider_payload={
            "id": "ord_already_created",
            "recovery_state": "completed",
        },
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 409


def test_recover_booking_returns_404_for_missing_booking(client):
    from uuid import uuid4

    response = client.post(
        f"/bookings/{uuid4()}/recover"
    )

    assert response.status_code == 404


def test_recover_booking_rejects_wrong_offer_id(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            return [
                valid_recovery_order(
                    booking.id,
                    offer_id="off_unrelated_001",
                )
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200
    assert response.json()["recovery_status"] == "invalid_match"

    db_session.refresh(booking)
    assert booking.provider_reference is None
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )


def test_recover_booking_rejects_invalid_amount(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            return [
                valid_recovery_order(
                    booking.id,
                    total_amount="not-a-number",
                )
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200
    assert response.json()["recovery_status"] == "invalid_match"

    db_session.refresh(booking)
    assert booking.provider_reference is None
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )


def test_recover_booking_rejects_invalid_currency(
    client, db_session, monkeypatch
):
    booking = create_recovery_booking(db_session)

    class FakeDuffelClient:
        def list_orders(self, offer_id):
            return [
                valid_recovery_order(
                    booking.id,
                    total_currency="eur",
                )
            ]

    monkeypatch.setattr(
        bookings_router,
        "DuffelClient",
        FakeDuffelClient,
    )

    response = client.post(
        f"/bookings/{booking.id}/recover"
    )

    assert response.status_code == 200
    assert response.json()["recovery_status"] == "invalid_match"

    db_session.refresh(booking)
    assert booking.provider_reference is None
    assert booking.provider_payload["recovery_state"] == (
        "creation_outcome_unknown"
    )
