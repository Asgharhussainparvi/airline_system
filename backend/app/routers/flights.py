from fastapi import APIRouter
from app.schemas import FlightSearchRequest
from app.services.duffel import DuffelClient

router = APIRouter(prefix="/flights", tags=["Flights"])


@router.post("/search")
def search_flights(payload: FlightSearchRequest) -> dict:
    """Search Duffel Test Mode and return the provider's offers unchanged."""
    client = DuffelClient()
    result = client.search(payload.origin, payload.destination, payload.departure_date, payload.adults, payload.cabin_class)
    return {"provider": "duffel_test", "data": result}
