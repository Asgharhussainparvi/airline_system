"""Safely verify a Duffel Test Mode token from the local environment.

PowerShell example:
  $env:DUFFEL_ACCESS_TOKEN = "duffel_test_..."  # set locally; never commit it
  $env:DUFFEL_TEST_ORIGIN = "LHR"
  $env:DUFFEL_TEST_DESTINATION = "JFK"
  $env:DUFFEL_TEST_DATE = "2027-02-15"
  python scripts/verify_duffel.py

The script never prints the token or stores it in a file.
"""
import os
import sys
from datetime import date

import httpx
from dotenv import load_dotenv

load_dotenv()


def main() -> int:
    token = os.getenv("DUFFEL_ACCESS_TOKEN", "")
    origin = os.getenv("DUFFEL_TEST_ORIGIN", "LHR").upper()
    destination = os.getenv("DUFFEL_TEST_DESTINATION", "JFK").upper()
    departure = os.getenv("DUFFEL_TEST_DATE", "")

    if not token:
        print("FAIL: DUFFEL_ACCESS_TOKEN is not set in this terminal.")
        return 2
    if not token.startswith("duffel_test_"):
        print("FAIL: token does not have the Duffel Test Mode prefix; no request sent.")
        return 2
    try:
        date.fromisoformat(departure)
    except ValueError:
        print("FAIL: set DUFFEL_TEST_DATE to a future YYYY-MM-DD date.")
        return 2

    headers = {
        "Authorization": f"Bearer {token}",
        "Duffel-Version": "v2",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    payload = {
        "data": {
            "slices": [{"origin": origin, "destination": destination, "departure_date": departure}],
            "passengers": [{"type": "adult"}],
            "cabin_class": "economy",
            "return_offers": True,
        }
    }
    try:
        response = httpx.post("https://api.duffel.com/air/offer_requests", headers=headers, json=payload, timeout=30)
    except httpx.HTTPError as exc:
        print(f"FAIL: network request could not reach Duffel ({type(exc).__name__}).")
        return 1

    if response.is_success:
        data = response.json().get("data", {})
        offers = data.get("offers", [])
        print("PASS: Duffel Test Mode authentication and offer-request endpoint succeeded.")
        print(f"Offer request ID: {data.get('id', 'not returned')}")
        print(f"Offers returned: {len(offers)}")
        print("No token was printed or saved. This test did not create an order.")
        return 0

    print(f"FAIL: Duffel returned HTTP {response.status_code}.")
    try:
        errors = response.json().get("errors", [])
        for error in errors[:2]:
            print(f"Provider message: {error.get('message', 'No message returned')}")
    except ValueError:
        print("Provider returned a non-JSON error response.")
    print("Token was not printed. Check that it is a valid Test Mode token and has not been revoked.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
