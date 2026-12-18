import atexit
import os
from threading import Lock
from datetime import date
from typing import Any

import httpx
from fastapi import HTTPException
import logging

DUFFEL_BASE_URL = "https://api.duffel.com"
logger = logging.getLogger(__name__)

_client_lock = Lock()
_shared_client: httpx.Client | None = None
_shared_token: str | None = None


def close_shared_client() -> None:
    with _client_lock:
        if _shared_client is not None:
            _shared_client.close()


atexit.register(close_shared_client)


def shared_client(token: str) -> httpx.Client:
    global _shared_client, _shared_token
    with _client_lock:
        if _shared_client is None or _shared_client.is_closed or _shared_token != token:
            if _shared_client is not None and not _shared_client.is_closed:
                _shared_client.close()
            limits = httpx.Limits(max_connections=12, max_keepalive_connections=6, keepalive_expiry=30)
            _shared_client = httpx.Client(
                base_url=DUFFEL_BASE_URL,
                headers={"Authorization": f"Bearer {token}", "Duffel-Version": "v2",
                         "Accept": "application/json", "Content-Type": "application/json"},
                timeout=httpx.Timeout(25, connect=5, pool=5),
                transport=httpx.HTTPTransport(retries=1, limits=limits),
            )
            _shared_token = token
        return _shared_client


class DuffelClient:
    """Small Duffel Test Mode client. Never logs or returns the access token."""

    def __init__(self) -> None:
        self.token = os.getenv("DUFFEL_ACCESS_TOKEN")
        if not self.token:
            raise HTTPException(status_code=503, detail="Duffel is not configured. Set DUFFEL_ACCESS_TOKEN in the server environment.")
        if not self.token.startswith("duffel_test_"):
            raise HTTPException(status_code=503, detail="Only a Duffel Test Mode token is accepted by this demo.")
        self.client = shared_client(self.token)

    def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self.client.request(method, path, **kwargs)
            response.raise_for_status()

            try:
                body = response.json()
            except ValueError as exc:
                raise HTTPException(
                    status_code=502,
                    detail="Duffel returned an invalid response.",
                ) from exc

            if not isinstance(body, dict):
                raise HTTPException(
                    status_code=502,
                    detail="Duffel returned an unexpected response.",
                )

            return body.get("data", {})

        except httpx.HTTPStatusError as exc:
            detail = "Duffel request failed"
            error_type = None
            error_code = None

            try:
                body = exc.response.json()
                errors = body.get("errors", []) if isinstance(body, dict) else []

                if errors and isinstance(errors[0], dict):
                    error = errors[0]
                    detail = error.get("message") or error.get("title") or detail
                    error_type = error.get("type")
                    error_code = error.get("code")

            except (ValueError, IndexError, AttributeError, TypeError):
                pass

            logger.warning(
                "Duffel API request failed: method=%s path=%s "
                "status_code=%s error_type=%s error_code=%s",
                method,
                path,
                exc.response.status_code,
                error_type,
                error_code,
            )

            if exc.response.status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail="Duffel resource not found.",
                ) from exc

            if exc.response.status_code == 422:
                if error_code == "invalid_phone_number":
                    message = (
                        "Duffel rejected the passenger phone number. "
                        "Use a valid international phone number."
                    )
                else:
                    message = detail

                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": error_code or "provider_validation_error",
                        "message": message,
                    },
                ) from exc

            raise HTTPException(
                status_code=502,
                detail="Duffel provider request failed. Please try again later.",
            ) from exc

        except httpx.RequestError as exc:
            logger.warning(
                "Duffel network request failed: method=%s path=%s error_type=%s",
                method,
                path,
                type(exc).__name__,
            )
            raise HTTPException(
                status_code=502,
                detail="Could not connect to Duffel. Please try again later.",
            ) from exc


    def search(self, origin: str, destination: str, departure_date: str, adults: int, cabin_class: str) -> dict[str, Any]:
        try:
            date.fromisoformat(departure_date)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="departure_date must be a valid YYYY-MM-DD date") from exc
        passengers = [{"type": "adult"} for _ in range(adults)]
        payload = {"data": {"slices": [{"origin": origin.upper(), "destination": destination.upper(), "departure_date": departure_date}], "passengers": passengers, "cabin_class": cabin_class, "return_offers": True}}
        return self.request("POST", "/air/offer_requests", json=payload)

    def create_order(
        self,
        offer_id: str,
        passengers: list[dict[str, Any]],
        metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "data": {
                "type": "hold",
                "selected_offers": [offer_id],
                "passengers": passengers,
                "metadata": metadata or {},
            }
        }

        return self.request("POST", "/air/orders", json=payload)

    def get_order(self, order_id: str) -> dict[str, Any]:
        """Retrieve an existing Duffel order by its provider order ID."""
        if not order_id or not order_id.strip():
            raise HTTPException(
                status_code=422,
                detail="A valid Duffel order ID is required.",
            )

        return self.request(
            "GET",
            f"/air/orders/{order_id.strip()}",
        )


    def list_orders(self, offer_id: str) -> list[dict[str, Any]]:
        """List all Duffel orders for an offer, following pagination."""
        if not offer_id or not offer_id.strip():
            raise HTTPException(
                status_code=422,
                detail="A valid offer ID is required.",
            )

        orders: list[dict[str, Any]] = []
        params: dict[str, Any] = {
            "offer_id": offer_id.strip(),
            "limit": 200,
        }
        seen_cursors: set[str] = set()

        try:
            while True:
                response = self.client.get(
                    "/air/orders",
                    params=params,
                )
                response.raise_for_status()

                try:
                    body = response.json()
                except ValueError as exc:
                    raise HTTPException(
                        status_code=502,
                        detail="Duffel returned an invalid response.",
                    ) from exc

                if not isinstance(body, dict):
                    raise HTTPException(
                        status_code=502,
                        detail="Duffel returned an invalid response.",
                    )

                page_orders = body.get("data")

                if not isinstance(page_orders, list):
                    raise HTTPException(
                        status_code=502,
                        detail="Duffel returned an invalid orders list.",
                    )

                orders.extend(page_orders)

                meta = body.get("meta")
                after = (
                    meta.get("after")
                    if isinstance(meta, dict)
                    else None
                )

                if after is None or after == "":
                    break

                if not isinstance(after, str) or after in seen_cursors:
                    raise HTTPException(
                        status_code=502,
                        detail="Duffel returned an invalid pagination cursor.",
                    )

                seen_cursors.add(after)

                params = {
                    "offer_id": offer_id.strip(),
                    "limit": 200,
                    "after": after,
                }

        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail="Duffel resource not found.",
                ) from exc

            raise HTTPException(
                status_code=502,
                detail="Duffel provider error while listing orders.",
            ) from exc

        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=502,
                detail="Could not connect to Duffel while listing orders.",
            ) from exc


        return orders


    def duffel_health_check() -> dict[str, Any]:
        client = DuffelClient()
        # GET /air/offer_requests is not used as an auth probe; this endpoint checks
        # the account without creating a search or booking.
        return client.request("GET", "/air/airports", params={"limit": 1})
