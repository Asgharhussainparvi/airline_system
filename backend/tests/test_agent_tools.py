
import pytest
from fastapi import HTTPException

from app.agent import tools


def make_offer(
    offer_id,
    price,
    airline="Test Airline",
    flight_number="123",

):
    return {
        "passengers": [
            {"id": "pas_test_123", "type": "adult"}
        ],
        "id": offer_id,
        "total_amount": price,
        "total_currency": "EUR",
        "live_mode": False,
        "owner": {
            "name": airline,
        },
        "slices": [
            {
                "segments": [
                    {
                        "marketing_carrier": {
                            "name": airline,
                        },
                        "operating_carrier": {
                            "name": airline,
                        },
                        "marketing_carrier_flight_number": flight_number,
                        "origin": {"iata_code": "KHI"},
                        "destination": {"iata_code": "DXB"},
                        "departing_at": "2027-01-15T10:00:00",
                        "arriving_at": "2027-01-15T12:00:00",
                        "duration": "PT2H",
                        "passengers": [
                            {
                                "baggages": [
                                    {
                                        "type": "checked",
                                        "quantity": 1,
                                    },
                                    {
                                        "type": "carry_on",
                                        "quantity": 1,
                                    },
                                ],
                            }
                        ],
                    }
                ]
            }
        ],
    "payment_requirements": {
    "requires_instant_payment": False,
},
    }


def valid_arguments():
    return {
        "origin": "KHI",
        "destination": "DXB",
        "departure_date": "2027-01-15",
        "adults": 1,
        "cabin_class": "economy",
    }


def test_search_flights_tool_success(monkeypatch):
    expected_offer = make_offer(
        "test_offer_123",
        "250.00",
        "Test Airline",
        "123",
    )

    class FakeDuffelClient:
        def search(self, **kwargs):
            assert kwargs == valid_arguments()
            return {"offers": [expected_offer]}

    monkeypatch.setattr(tools, "DuffelClient", FakeDuffelClient)

    result = tools.search_flights_tool(valid_arguments())

    assert result["provider"] == "duffel_test"
    assert result["total_offers_found"] == 1
    assert result["offers_returned"] == 1


    offer = result["offers"][0]

    assert offer["offer_id"] == "test_offer_123"
    assert offer["price"] == "250.00"
    assert offer["currency"] == "EUR"
    assert offer["airline"] == "Test Airline"
    assert offer["stops"] == 0
    assert offer["passenger_ids"] == ["pas_test_123"]

    segment = offer["segments"][0]

    assert segment["flight_number"] == "123"
    assert segment["origin"] == "KHI"
    assert segment["destination"] == "DXB"
    assert segment["departure"] == "2027-01-15T10:00:00"
    assert segment["arrival"] == "2027-01-15T12:00:00"
    assert segment["baggage"] == [
        {"type": "checked", "quantity": 1},
        {"type": "carry_on", "quantity": 1},
    ]


def test_search_flights_tool_sorts_by_price(monkeypatch):

    offers = [
        make_offer("offer_expensive", "500.00"),
        make_offer("offer_cheap", "100.00"),
        make_offer("offer_middle", "250.00"),
    ]

    class FakeDuffelClient:
        def search(self, **kwargs):
            return {"offers": offers}

    monkeypatch.setattr(tools, "DuffelClient", FakeDuffelClient)

    result = tools.search_flights_tool(valid_arguments())

    prices = [offer["price"] for offer in result["offers"]]

    assert prices == ["100.00", "250.00", "500.00"]


def test_search_flights_tool_returns_maximum_ten_offers(monkeypatch):
    offers = [
        make_offer(f"offer_{i}", f"{100 + i}.00")
        for i in range(15)
    ]

    class FakeDuffelClient:
        def search(self, **kwargs):
            return {"offers": offers}

    monkeypatch.setattr(tools, "DuffelClient", FakeDuffelClient)

    result = tools.search_flights_tool(valid_arguments())

    assert result["total_offers_found"] == 15
    assert result["offers_returned"] == 10
    assert len(result["offers"]) == 10


def test_search_flights_tool_rejects_invalid_airport(monkeypatch):
    def unexpected_client():
        pytest.fail("Duffel should not be called for invalid input.")

    monkeypatch.setattr(tools, "DuffelClient", unexpected_client)

    arguments = valid_arguments()
    arguments["origin"] = "KH"

    with pytest.raises(HTTPException) as exc_info:
        tools.search_flights_tool(arguments)

    assert exc_info.value.status_code == 422


def test_search_flights_tool_rejects_invalid_cabin_class():
    arguments = valid_arguments()
    arguments["cabin_class"] = "luxury"

    with pytest.raises(HTTPException) as exc_info:
        tools.search_flights_tool(arguments)

    assert exc_info.value.status_code == 422



def test_search_flights_tool_respects_requested_limit(monkeypatch):
    offers = [
        make_offer(f"offer_{i}", f"{100 + i}.00")
        for i in range(15)
    ]

    class FakeDuffelClient:
        def search(self, **kwargs):
            return {"offers": offers}

    monkeypatch.setattr(tools, "DuffelClient", FakeDuffelClient)

    arguments = valid_arguments()
    arguments["result_limit"] = 5

    result = tools.search_flights_tool(arguments)

    assert result["total_offers_found"] == 15
    assert result["offers_returned"] == 5
    assert result["requested_result_limit"] == 5
    assert len(result["offers"]) == 5


def test_search_flights_tool_defaults_to_ten_offers(monkeypatch):
    offers = [
        make_offer(f"offer_{i}", f"{100 + i}.00")
        for i in range(15)
    ]

    class FakeDuffelClient:
        def search(self, **kwargs):
            return {"offers": offers}

    monkeypatch.setattr(tools, "DuffelClient", FakeDuffelClient)

    result = tools.search_flights_tool(valid_arguments())

    assert result["requested_result_limit"] == 10
    assert result["offers_returned"] == 10
    assert len(result["offers"]) == 10


def test_search_flights_tool_rejects_limit_above_ten():
    arguments = valid_arguments()
    arguments["result_limit"] = 11

    with pytest.raises(HTTPException) as exc_info:
        tools.search_flights_tool(arguments)

    assert exc_info.value.status_code == 422


def test_search_discards_other_departure_dates_and_filters_nonstop_before_limiting(monkeypatch):
    wrong_date = make_offer("wrong_date", "20")
    wrong_date["slices"][0]["segments"][0]["departing_at"] = "2027-01-27T10:00:00"
    connection = make_offer("connection", "30")
    connection["slices"][0]["segments"].append(make_offer("next_segment", "30")["slices"][0]["segments"][0])
    nonstop = make_offer("nonstop", "40")

    class FakeDuffelClient:
        def search(self, **kwargs):
            return {"offers": [wrong_date, connection, nonstop]}

    monkeypatch.setattr(tools, "DuffelClient", FakeDuffelClient)
    result = tools.search_flights_tool({**valid_arguments(), "result_limit": 1, "nonstop_only": True})

    assert [offer["offer_id"] for offer in result["offers"]] == ["nonstop"]
