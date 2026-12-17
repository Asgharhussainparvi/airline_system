import json
import logging
import os
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import check_database_connection
from app.routers import agent, airlines, auth, booking_actions, bookings, customers, employee, finance, flights, portal, reporting, support
from app.security import frontend_origins

production = os.getenv("APP_ENV", "development") == "production"
app = FastAPI(
    title="AI-Powered Airline Ticketing System",
    version="1.0.0",
    docs_url=None if production else "/docs",
    redoc_url=None if production else "/redoc",
    openapi_url=None if production else "/openapi.json",
)
logger = logging.getLogger("uvicorn.error")
app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.middleware("http")
async def request_metrics(request: Request, call_next):
    start = perf_counter()
    request_id = uuid4().hex
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        logger.info("%s", json.dumps({
            "event": "api.request",
            "request_id": request_id,
            "method": request.method,
            "route": getattr(request.scope.get("route"), "path", "unmatched"),
            "status": status,
            "duration_ms": round((perf_counter() - start) * 1000, 1),
        }))


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    fields = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": fields})


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready", tags=["Health"])
def readiness():
    ready = check_database_connection()
    return JSONResponse({"status": "ready" if ready else "unavailable"}, status_code=200 if ready else 503)


for module in (auth, customers, airlines, flights, bookings, agent, portal, employee, reporting, finance, booking_actions, support):
    app.include_router(module.router)
