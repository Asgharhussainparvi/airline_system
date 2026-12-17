from decimal import Decimal

from app.models import Booking
from app.routers import booking_actions

from test_accounts_api import account, sign_in


def test_support_request_and_reply_are_scoped(anonymous_client, db_session):
    client = anonymous_client
    customer = account(db_session, "customer", "traveler")
    first = sign_in(client, customer)
    response = client.post("/customer/support", headers=first, json={
        "subject": "Booking help", "message": "Please check my itinerary.",
    })
    assert response.status_code == 201
    request_id = response.json()["id"]

    other = sign_in(client, account(db_session, "customer", "other"))
    assert client.get("/customer/support", headers=other).json() == []
    path = f"/admin/support/{request_id}/reply"
    reply = {"response": "Your itinerary is available under My Bookings."}
    assert client.post(path, headers=other, json=reply).status_code == 403

    staff = sign_in(client, account(db_session, "support_agent", "support"))
    assert client.get("/admin/support", headers=staff).json()[0]["id"] == request_id
    assert client.post(path, headers=staff, json=reply).status_code == 204
    assert client.post(path, headers=staff, json=reply).status_code == 409
    assert client.get("/customer/support", headers=first).json()[0]["response"] == reply["response"]
    assert client.get("/customer/notifications", headers=first).json()[0]["subject"] == "Support replied"


def test_finance_keeps_test_holds_and_pending_payments_out_of_revenue(client, db_session):
    test_booking = Booking(offer_id="off_demo", currency="USD", total_amount="90.25")
    live = Booking(offer_id="off_live_fixture", currency="USD", total_amount="90.25", live_mode=True)
    db_session.add_all([test_booking, live])
    db_session.commit()
    entry = {
        "booking_id": str(test_booking.id), "status": "pending", "reference": "deposit-record",
        "occurred_on": "2024-01-01", "currency": "USD", "amount": "40.15",
    }
    assert client.post("/admin/finance/payments", json=entry).status_code == 409
    entry["booking_id"] = str(live.id)
    response = client.post("/admin/finance/payments", json=entry)
    assert response.status_code == 201
    payment_id = response.json()["id"]
    finances = f"/bookings/{live.id}/finance"
    before = client.get(finances).json()
    assert Decimal(before["collected"]) == Decimal("0")
    assert Decimal(before["outstanding"]) == Decimal("90.25")

    result = client.patch(f"/admin/finance/transactions/payments/{payment_id}", json={"status": "settled"})
    assert result.status_code == 200
    refund = {key: entry[key] for key in ("occurred_on", "currency")}
    refund.update(payment_id=payment_id, status="settled", amount="40.16", reference="refund-oversized")
    assert client.post("/admin/finance/refunds", json=refund).status_code == 409
    refund.update(amount="10.10", reference="refund-record")
    assert client.post("/admin/finance/refunds", json=refund).status_code == 201
    after = client.get(finances).json()
    assert Decimal(after["net_collected"]) == Decimal("30.05")
    assert Decimal(after["outstanding"]) == Decimal("50.10")
    report = client.get("/admin/finance/reports?date_from=2024-01-01&date_to=2024-01-31&export=csv")
    assert report.status_code == 200
    assert "40.150000,10.100000,0,30.050000" in report.text


def test_test_itinerary_and_cancellation_require_provider_evidence(client, db_session, monkeypatch):
    order = {
        "id": "ord_test", "live_mode": False, "booking_reference": "AB123",
        "payment_status": {"awaiting_payment": True},
    }
    booking = Booking(offer_id="off_demo", provider="duffel_test", provider_reference="AB123",
                      provider_payload=order, currency="USD", total_amount="90.25")
    db_session.add(booking)
    db_session.commit()

    class Provider:
        def get_order(self, order_id):
            assert order_id == "ord_test"
            return order

    monkeypatch.setattr(booking_actions, "DuffelClient", Provider)
    base = f"/bookings/{booking.id}"
    pdf = client.get(base + "/itinerary.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert client.post(base + "/cancellation", json={"reason": "Cancel hold"}).status_code == 202
    sync = f"/admin/cancellations/{booking.id}/sync"
    assert client.post(sync).status_code == 409
    order.update(
        cancelled_at="2024-01-02T00:00:00Z",
        cancellation={
            "id": "ore_test", "confirmed_at": "2024-01-02T00:00:00Z",
            "refund_amount": "0.00", "refund_currency": "USD",
        },
    )
    assert client.post(sync).json() == {"status": "confirmed"}
    assert client.get(base).json()["status"] == "cancelled"
