from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from app.db import get_db
from app.routers.auth import limit
from app.security import Principal, require
from app.schemas import FlightSearchRequest
from app.services.duffel import DuffelClient

router = APIRouter(prefix="/flights", tags=["Flights"])


@router.post("/search")
def search_flights(
    payload: FlightSearchRequest, request: Request,
    db: Session = Depends(get_db), principal: Principal = Depends(require("flight.search")),
) -> dict:
    """Search Duffel Test Mode and return the provider's offers unchanged."""
    limit(request, db, "flight-search", str(principal.id), maximum=30)
    client = DuffelClient()
    result = client.search(payload.origin, payload.destination, payload.departure_date, payload.adults, payload.cabin_class)
    return {"provider": "duffel_test", "data": result}
