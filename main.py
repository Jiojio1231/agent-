"""FastAPI application entrypoint."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI

from enterprise_agent.api.exception_handlers import register_exception_handlers
from enterprise_agent.api.routes import chat, health
from enterprise_agent.core.config import Settings, get_settings
from enterprise_agent.core.container import AppContainer
from enterprise_agent.core.logging import setup_logging
from enterprise_agent.core.middleware import RequestContextMiddleware
from enterprise_agent.core.security import RateLimiter
from enterprise_agent.services.agent_service import AgentService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
        app.state.started_at = time.monotonic()

        service = AgentService(settings)
        await service.startup()
        container = AppContainer(
            settings=settings,
            agent_service=service,
            tool_registry=service.registry,
        )
        app.state.container = container
        try:
            yield
        finally:
            await container.aclose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Enterprise agent service built with FastAPI and LangGraph.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestContextMiddleware, settings=settings)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(chat.router)
    return app


app = create_app()