from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.startup import run_startup_checks


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Start it with: uvicorn app.main:create_app --factory"""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    production = settings.app_env == "production"

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        run_startup_checks(settings)
        yield

    app = FastAPI(
        lifespan=lifespan,
        title="CivicFlow AI API",
        version="0.1.0",
        # The interactive API pages are for development only.
        docs_url=None if production else "/api/docs",
        redoc_url=None,
        openapi_url=None if production else "/api/openapi.json",
    )
    register_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Accept", "X-CSRF-Token", "Idempotency-Key"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    # Added last, so it is outermost: every response, including CORS replies, gets an ID.
    app.add_middleware(RequestContextMiddleware)

    app.include_router(api_router)
    return app
