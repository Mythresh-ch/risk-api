"""FastAPI application entrypoint: app instance, routers, exception handlers,
and startup/shutdown lifecycle.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import close_mongo_connection, connect_to_mongo, ping_mongo
from app.models import HealthResponse
from app.routers import risks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("risk_library")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Startup: connect to Mongo, failing fast with a clear message if unreachable
    # rather than starting the app in a broken state.
    try:
        await connect_to_mongo()
    except RuntimeError as exc:
        logger.error("Startup aborted: %s", exc)
        raise
    yield
    # Shutdown
    await close_mongo_connection()


app = FastAPI(
    title="Risk Library API",
    description="A reference/demo API for cataloging AI system risks (RAG, Agentic, and beyond).",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS is enabled here for local development/demo convenience. Configure
# CORS_ORIGINS (comma-separated) in the environment to restrict this in
# any non-local deployment — do not ship "*" to production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(risks.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Turn Pydantic/FastAPI's default 422 into a structured 400 response."""
    field_errors = [
        {
            "field": ".".join(str(loc) for loc in error["loc"] if loc != "body"),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": "Validation failed", "detail": field_errors},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Ensure HTTPExceptions (404s, 400s raised in handlers, etc.) use the same envelope."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "detail": None},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unexpected errors: never leak internals to the client."""
    logger.exception("Unhandled exception while processing %s %s", request.method, request.url)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "Internal server error", "detail": "An unexpected error occurred."},
    )


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    mongo_connected = await ping_mongo()
    return HealthResponse(
        status="ok" if mongo_connected else "degraded",
        mongo_connected=mongo_connected,
    )
