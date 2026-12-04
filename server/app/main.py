from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.catalog import load_catalog
from app.clock import Clock
from app.config import Settings
from app.errors import ProtocolError
from app.store import InMemoryStore
from app.transports.mcp import create_mcp_router
from app.transports.rest import create_rest_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    server_root = Path(__file__).resolve().parents[1]
    catalog_path = settings.catalog_csv if settings.catalog_csv.is_absolute() else server_root / settings.catalog_csv
    catalog = load_catalog(catalog_path)

    app.state.settings = settings
    app.state.store = InMemoryStore(
        clock=Clock(),
        catalog=catalog,
        ttl_seconds=settings.state_ttl_seconds,
        max_records=settings.state_max_records,
        auto_approve_proofs=settings.auto_approve_proofs,
    )

    def base_url_from_request(request: Request) -> str:
        if settings.public_base_url:
            return settings.public_base_url.rstrip("/")
        return str(request.base_url).rstrip("/")

    app.state.base_url_from_request = base_url_from_request
    app.state.started_at = datetime.now(timezone.utc)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="UCP Print Demo Store", version="0.2.0", lifespan=lifespan)

    @app.exception_handler(ProtocolError)
    async def protocol_error_handler(_: Request, exc: ProtocolError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message})

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": "Malformed request body", "detail": exc.errors()})

    @app.exception_handler(ValueError)
    async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        if "Idempotency-Key" in str(exc):
            return JSONResponse(status_code=409, content={"error": str(exc)})
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.exception_handler(Exception)
    async def generic_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": f"Malformed request: {exc}"})

    app.include_router(create_rest_router())
    app.include_router(create_mcp_router())
    return app


def run() -> None:
    settings = Settings.from_env()
    uvicorn.run("app.main:create_app", host=settings.host, port=settings.port, factory=True)