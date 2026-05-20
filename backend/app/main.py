from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.infra.config import Settings, get_settings
from app.infra.logging import configure_logging
from app.infra.readiness import check_readiness
from app.infra.tracing import configure_tracing
from app.infra.vault import VaultClient, VaultUnavailableError


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings, service_name="maintainers-copilot-api")

    vault = VaultClient(settings=settings)
    if settings.strict_boot:
        try:
            await vault.ensure_available()
        except VaultUnavailableError as exc:
            raise RuntimeError("Vault is required in strict boot mode") from exc

    app.state.settings = settings
    app.state.vault = vault
    yield
    await vault.aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is not None:
        get_settings.cache_clear()
        get_settings.override = settings

    app = FastAPI(
        title="Maintainer's Copilot API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(api_router)
    return app


app = create_app()
