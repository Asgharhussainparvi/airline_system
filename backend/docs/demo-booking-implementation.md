# Demo booking implementation

## Scope
This implementation uses Duffel Test Mode only. It does not connect to AirSial or Airblue and does not issue real tickets. AirSial and Airblue remain future scope pending official documentation and authorized access.

## Configure locally
Set `DATABASE_URL` and `DUFFEL_ACCESS_TOKEN` in the local server environment. The backend rejects tokens that do not begin with `duffel_test_`. Never commit `.env` or share the token in chat.

Verify the token from the project root:

```powershell
$env:DUFFEL_TEST_ORIGIN = "LHR"
$env:DUFFEL_TEST_DESTINATION = "JFK"
$env:DUFFEL_TEST_DATE = "2027-02-15"
python scripts/verify_duffel.py
```

Choose a valid future date when running the command. A successful response verifies authentication and offer search only; it does not create an order.

## Database migration

```powershell
python -m alembic upgrade head
```

This adds `bookings` and `passengers` while preserving the existing `customers` and `airlines` tables.

## API

- `POST /flights/search` — search Duffel Test Mode offers.
- `POST /bookings` — create a Duffel test order from an offer ID and passenger details.
- `GET /bookings` — list locally recorded bookings.
- `GET /bookings/{booking_id}` — retrieve a booking.

The booking endpoint sends a balance payment instruction in the provider test environment. It records provider order metadata and the `live_mode` flag. A successful test order is not a real ticket or a real-money transaction.
