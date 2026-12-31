"""FastAPI application factory.

Start locally (from ``backend/``)::

    .venv\\Scripts\\python -m uvicorn app.main:app --reload --port 8000

The schema is created and upgraded only by Alembic (``alembic upgrade head``); the app
never calls ``Base.metadata.create_all``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.security import REQUEST_ID_HEADER, request_context_middleware
from app.core.tokens import CLIENT_HEADER, CSRF_HEADER
from app.db.session import build_engine_from_settings, build_session_factory
from app.services.auth_service import AuthLimiters
from app.storage import LocalFileStorage, StorageBackend

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None, storage: StorageBackend | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    engine = build_engine_from_settings(settings)
    if storage is None:
        local = LocalFileStorage(settings.storage_path)
        local.ensure_root()
        storage = local

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        summary="AutoInspect AI API (research prototype).",
        description=(
            "Cookie-based authentication, owner-scoped vehicles, inspections and private "
            "photo storage. Predictions are never simulated: analysis requests return 503 "
            "ANALYSIS_UNAVAILABLE until trained models are registered and active."
        ),
        openapi_url=f"{API_PREFIX}/openapi.json" if settings.docs_enabled else None,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.storage = storage
    # Loaded (or generated, in development) on first use, so importing the app never writes.
    app.state.secret_key = None
    app.state.auth_limiters = AuthLimiters.from_settings(settings)

    # Starlette runs the middleware added last first: CORS is outermost so that even early
    # rejections (403/413 from the request middleware) carry CORS headers for allowed origins.
    app.middleware("http")(request_context_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,  # explicit list only; never "*"
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", REQUEST_ID_HEADER, CSRF_HEADER, CLIENT_HEADER],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
        max_age=600,
    )
    register_exception_handlers(app)
    app.include_router(api_router, prefix=API_PREFIX)
    return app


app = create_app()
