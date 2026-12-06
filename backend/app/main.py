import hmac
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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


origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

configured_origins = os.getenv("FRONTEND_ORIGIN", "")
origins.extend(
    origin.strip()
    for origin in configured_origins.split(",")
    if origin.strip()
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(set(origins)),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def demo_access_middleware(request: Request, call_next):
    if request.method == "OPTIONS" or request.url.path in {
        "/health",
        "/openapi.json",
        "/auth/verify",
    }:
        return await call_next(request)

    expected_password = os.getenv("DEMO_ACCESS_PASSWORD")

    if not expected_password:
        return JSONResponse(
            status_code=503,
            content={"detail": "Demo access is not configured on the server."},
        )

    authorization = request.headers.get("Authorization", "")
    prefix = "Bearer "

    if not authorization.startswith(prefix):
        return JSONResponse(
            status_code=401,
            content={"detail": "Demo login required."},
        )

    supplied_password = authorization[len(prefix):]

    if not hmac.compare_digest(supplied_password, expected_password):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid demo access password."},
        )

    return await call_next(request)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Report whether the API process is responding."""
    return {"status": "ok"}


@app.post("/auth/verify", tags=["Authentication"])
async def verify_demo_access(request: Request):
    """Verify the shared demo password without exposing it."""
    expected_password = os.getenv("DEMO_ACCESS_PASSWORD")

    if not expected_password:
        return JSONResponse(
            status_code=503,
            content={"detail": "Demo access is not configured on the server."},
        )

    try:
        payload = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"detail": "Invalid request body."},
        )

    supplied_password = payload.get("password", "") if isinstance(payload, dict) else ""

    if not isinstance(supplied_password, str) or not hmac.compare_digest(
        supplied_password,
        expected_password,
    ):
        return JSONResponse(
            status_code=401,
            content={"detail": "Incorrect demo access password."},
        )

    return {"authenticated": True}


app.include_router(customers_router)
app.include_router(airlines_router)
app.include_router(flights_router)
app.include_router(bookings_router)
app.include_router(agent_router)
