from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.infra.config import Settings, get_settings
from app.infra.logging import configure_logging
from app.infra.tracing import configure_tracing


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings, service_name="maintainers-copilot-model-server")
    app.state.settings = settings
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is not None:
        get_settings.cache_clear()
        get_settings.override = settings

    app = FastAPI(
        title="Maintainer's Copilot Model Server",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(api_router)
    return app


app = create_app()
