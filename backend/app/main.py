
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.airlines import router as airlines_router
from app.routers.customers import router as customers_router
from app.routers.flights import router as flights_router
from app.routers.bookings import router as bookings_router
from app.routers.agent import router as agent_router

app = FastAPI(
    title="AI-Powered Airline Ticketing System",
    description="Backend API for the Airline Ticketing FYP.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://stove-valley-hefty.ngrok-free.dev",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Report whether the API process is responding."""
    return {"status": "ok"}


app.include_router(customers_router)
app.include_router(airlines_router)
app.include_router(flights_router)
app.include_router(bookings_router)
app.include_router(agent_router)
