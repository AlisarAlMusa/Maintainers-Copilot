from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

import asyncio

from app.api.router import api_router
from app.infra.config import Settings, get_settings
from app.infra.dependencies import build_reranker_service
from app.infra.logging import configure_logging
from app.infra.tracing import configure_tracing
from app.infra.vault import VaultClient, VaultUnavailableError

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings, service_name="maintainers-copilot-model-server")

    vault = VaultClient(settings=settings)
    try:
        await vault.ensure_available()
        vault_secrets = await vault.fetch_app_secrets()
        settings = settings.model_copy(update=vault_secrets)
        get_settings.cache_clear()
        get_settings.override = settings  # type: ignore[attr-defined]
        log.info("vault.secrets.loaded", secret_count=len(vault_secrets))
    except VaultUnavailableError as exc:
        if settings.strict_boot:
            raise RuntimeError("Vault is required in strict_boot mode") from exc
        log.warning("vault.unavailable", reason=str(exc))

    app.state.settings = settings
    app.state.vault = vault

    log.info("reranker.loading", model="cross-encoder/ms-marco-MiniLM-L-6-v2")
    app.state.reranker = await asyncio.to_thread(build_reranker_service)
    log.info("reranker.ready")

    yield

    await vault.aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is not None:
        get_settings.cache_clear()
        get_settings.override = settings  # type: ignore[attr-defined]

    app = FastAPI(
        title="Maintainer's Copilot Model Server",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(api_router)
    return app


app = create_app()
