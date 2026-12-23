from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from taskiq import InMemoryBroker

from app.broker import broker
from app.core.config import Settings, get_settings
from app.core.exceptions import ERROR_RESPONSES, PROBLEM_JSON, register_exception_handlers
from app.core.ioc import create_container
from app.core.logging import configure_logging
from app.core.metrics import METRICS_PATH, MetricsMiddleware, metrics_response
from app.core.observability import init_error_reporting
from app.core.openapi import document_problem_errors, generate_operation_id
from app.core.request_id import RequestIdMiddleware
from app.core.security import TokenEncoder
from app.modules import MODULE_ROUTERS


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    init_error_reporting(settings)

    tokens = TokenEncoder(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        # The API only queues tasks. The in-memory test broker is started once per test session.
        queues = not isinstance(broker, InMemoryBroker)
        if queues:
            await broker.startup()
        yield
        if queues:
            await broker.shutdown()
        await app.state.dishka_container.close()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        generate_unique_id_function=generate_operation_id,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    # Added last, so it wraps CORS: even a preflight or a CORS rejection carries an id.
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    for router in MODULE_ROUTERS:
        app.include_router(
            router,
            prefix=settings.api_prefix,
            responses=ERROR_RESPONSES,
        )

    if settings.metrics_enabled:
        app.add_api_route(METRICS_PATH, metrics_response, include_in_schema=False)
        # Added last, so metrics wrap every other middleware and count error responses too.
        app.add_middleware(MetricsMiddleware, routes=app.routes)

    document_problem_errors(app, PROBLEM_JSON)
    setup_dishka(create_container(settings, tokens), app)
    return app


app = create_app()
