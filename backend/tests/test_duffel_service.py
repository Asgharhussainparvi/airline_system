
import httpx
import pytest
from fastapi import HTTPException

from app.services.duffel import DuffelClient


@pytest.fixture
def duffel_client(monkeypatch):
    monkeypatch.setenv("DUFFEL_ACCESS_TOKEN", "duffel_test_fake_token")

    client = DuffelClient()

    yield client

    try:
        client.client.close()
    except Exception:
        pass


def test_get_order_successfully(duffel_client, monkeypatch):
    expected_order = {
        "id": "ord_test_001",
        "booking_reference": "TEST123",
        "type": "hold",
        "total_amount": "250.00",
        "total_currency": "EUR",
        "live_mode": False,
    }

    def fake_request(method, path, **kwargs):
        assert method == "GET"
        assert path == "/air/orders/ord_test_001"
        return expected_order

    monkeypatch.setattr(duffel_client, "request", fake_request)

    result = duffel_client.get_order("ord_test_001")

    assert result == expected_order
    assert result["id"] == "ord_test_001"
    assert result["type"] == "hold"
    assert result["live_mode"] is False


def test_get_order_rejects_empty_order_id(duffel_client):
    with pytest.raises(HTTPException) as exc_info:
        duffel_client.get_order(" ")

    assert exc_info.value.status_code == 422


def test_get_order_handles_provider_404(duffel_client, monkeypatch):
    def fake_request(method, path, **kwargs):
        request = httpx.Request(method, "https://api.duffel.com" + path)
        response = httpx.Response(
            404,
            request=request,
            json={
                "errors": [
                    {"message": "Order not found"}
                ]
            },
        )
        raise HTTPException(
            status_code=502,
            detail="Duffel provider error: Order not found",
        )

    monkeypatch.setattr(duffel_client, "request", fake_request)

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.get_order("ord_missing")

    assert exc_info.value.status_code == 502
    assert "Order not found" in exc_info.value.detail


def test_get_order_handles_network_failure(duffel_client, monkeypatch):
    def fake_request(method, path, **kwargs):
        raise HTTPException(
            status_code=502,
            detail="Could not connect to Duffel.",
        )

    monkeypatch.setattr(duffel_client, "request", fake_request)

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.get_order("ord_test_001")

    assert exc_info.value.status_code == 502



def test_list_orders_single_page(duffel_client, monkeypatch):
    expected_orders = [
        {"id": "ord_001"},
        {"id": "ord_002"},
    ]

    def fake_get(path, params):
        assert path == "/air/orders"
        assert params == {"offer_id": "off_001", "limit": 200}

        return httpx.Response(
            200,
            request=httpx.Request("GET", "https://api.duffel.com/air/orders"),
            json={"data": expected_orders, "meta": {"after": None}},
        )

    monkeypatch.setattr(duffel_client.client, "get", fake_get)

    result = duffel_client.list_orders("off_001")

    assert result == expected_orders


def test_list_orders_multiple_pages(duffel_client, monkeypatch):
    calls = []

    def fake_get(path, params):
        calls.append(params.copy())

        if len(calls) == 1:
            return httpx.Response(
                200,
                request=httpx.Request("GET", "https://api.duffel.com/air/orders"),
                json={
                    "data": [{"id": "ord_001"}],
                    "meta": {"after": "cursor_001"},
                },
            )

        return httpx.Response(
            200,
            request=httpx.Request("GET", "https://api.duffel.com/air/orders"),
            json={
                "data": [{"id": "ord_002"}],
                "meta": {"after": None},
            },
        )

    monkeypatch.setattr(duffel_client.client, "get", fake_get)

    result = duffel_client.list_orders("off_001")

    assert result == [
        {"id": "ord_001"},
        {"id": "ord_002"},
    ]
    assert len(calls) == 2
    assert calls[1]["after"] == "cursor_001"


def test_list_orders_empty_result(duffel_client, monkeypatch):
    def fake_get(path, params):
        return httpx.Response(
            200,
            request=httpx.Request("GET", "https://api.duffel.com/air/orders"),
            json={"data": [], "meta": {"after": None}},
        )

    monkeypatch.setattr(duffel_client.client, "get", fake_get)

    assert duffel_client.list_orders("off_001") == []


def test_list_orders_handles_network_failure(duffel_client, monkeypatch):
    def fake_get(path, params):
        raise httpx.ConnectError("Connection failed")

    monkeypatch.setattr(duffel_client.client, "get", fake_get)

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.list_orders("off_001")

    assert exc_info.value.status_code == 502


def test_list_orders_rejects_repeated_cursor(
    duffel_client, monkeypatch
):
    def fake_get(path, params):
        return httpx.Response(
            200,
            request=httpx.Request(
                "GET",
                "https://api.duffel.com/air/orders",
            ),
            json={
                "data": [{"id": "ord_001"}],
                "meta": {"after": "same_cursor"},
            },
        )

    monkeypatch.setattr(duffel_client.client, "get", fake_get)

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.list_orders("off_001")

    assert exc_info.value.status_code == 502
    assert "pagination cursor" in exc_info.value.detail


def test_list_orders_handles_provider_error(
    duffel_client, monkeypatch
):
    def fake_get(path, params):
        request = httpx.Request(
            "GET",
            "https://api.duffel.com/air/orders",
        )
        response = httpx.Response(
            500,
            request=request,
            json={"errors": [{"message": "Provider unavailable"}]},
        )
        raise httpx.HTTPStatusError(
            "Provider error",
            request=request,
            response=response,
        )

    monkeypatch.setattr(duffel_client.client, "get", fake_get)

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.list_orders("off_001")

    assert exc_info.value.status_code == 502


def test_request_preserves_invalid_phone_validation_error(
    duffel_client, monkeypatch
):
    request = httpx.Request(
        "POST",
        "https://api.duffel.com/air/orders",
    )

    response = httpx.Response(
        422,
        request=request,
        json={
            "errors": [
                {
                    "type": "validation_error",
                    "code": "invalid_phone_number",
                    "message": "Field 'phone_number' is invalid",
                }
            ]
        },
    )

    def fake_request(method, path, **kwargs):
        return response

    monkeypatch.setattr(
        duffel_client.client,
        "request",
        fake_request,
    )

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.request(
            "POST",
            "/air/orders",
            json={"data": {}},
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == {
        "code": "invalid_phone_number",
        "message": (
            "Duffel rejected the passenger phone number. "
            "Use a valid international phone number."
        ),
    }


def test_request_preserves_invalid_order_create_type_validation_error(
    duffel_client, monkeypatch
):
    request = httpx.Request(
        "POST",
        "https://api.duffel.com/air/orders",
    )

    response = httpx.Response(
        422,
        request=request,
        json={
            "errors": [
                {
                    "type": "invalid_state_error",
                    "code": "invalid_order_create_type",
                    "message": "The selected offer does not support this order type.",
                }
            ]
        },
    )

    def fake_request(method, path, **kwargs):
        return response

    monkeypatch.setattr(
        duffel_client.client,
        "request",
        fake_request,
    )

    with pytest.raises(HTTPException) as exc_info:
        duffel_client.request(
            "POST",
            "/air/orders",
            json={"data": {"type": "hold"}},
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == {
        "code": "invalid_order_create_type",
        "message": (
            "The selected offer does not support this order type."
        ),
    }