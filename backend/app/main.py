"""Puts the application together. Start it with: uvicorn app.main:app --port 8001"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import error_handlers, request_log
from app.config import load_settings
from app.frappe_client import FrappeClient
from app.routes import router
from app.ticket_service import TicketService


def create_app(frappe: FrappeClient | None = None) -> FastAPI:
    """Without an argument, the connection to Frappe is made from backend/.env."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = frappe or _client_from_settings()
        app.state.tickets = TicketService(client)
        yield
        client.close()

    app = FastAPI(
        title="Campus Helpdesk API",
        version="0.1.0",
        description="Tickets are stored in Frappe Helpdesk. This API validates and forwards.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    # A website can point its own name to 127.0.0.1. Its pages would then count as pages of this API
    # and could read tickets. The name in the request gives them away.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    error_handlers.install(app)
    request_log.install(app)
    app.include_router(router)
    return app


def _client_from_settings() -> FrappeClient:
    settings = load_settings()
    request_log.configure(settings.log_level)
    return FrappeClient(
        url=str(settings.frappe_url),
        api_key=settings.frappe_api_key.get_secret_value(),
        api_secret=settings.frappe_api_secret.get_secret_value(),
        timeout=settings.frappe_timeout_seconds,
    )


app = create_app()
