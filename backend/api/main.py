"""Application factory."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from backend.api.config import Settings, get_settings
from backend.api.db import make_engine, make_session_factory
from backend.api.logging_config import configure_logging
from backend.api.routes import chat, files, health
from backend.api.storage import build_storage
from backend.providers import build_provider

logger = logging.getLogger("backend.request")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    engine = make_engine(settings)
    app = FastAPI(title="aws-ecs-chatbot-service", version="0.1.0")
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.provider = build_provider(settings)
    app.state.storage = build_storage(settings)

    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(files.router)
    return app


app = create_app()
