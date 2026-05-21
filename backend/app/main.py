from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from app.api.router import api_router
from app.infra.config import Settings, get_settings
from app.infra.db import dispose_engine, init_engine
from app.infra.dependencies import set_embedding_client, set_rag_service
from app.infra.embedding import AsyncEmbeddingClient, EmbeddingError
from app.infra.logging import configure_logging
from app.infra.tracing import configure_tracing
from app.infra.vault import VaultClient, VaultUnavailableError
from app.services.rag_service import RagService

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Bootstrap settings from .env (only non-secret fields are populated at this point)
    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings, service_name="maintainers-copilot-api")

    # Fetch secrets from Vault and rebuild settings with all secrets populated
    vault = VaultClient(settings=settings)
    try:
        await vault.ensure_available()
        vault_secrets = await vault.fetch_app_secrets()
        settings = settings.model_copy(update=vault_secrets)
        # Replace the cached settings so every dependency receives the hydrated version
        get_settings.cache_clear()
        get_settings.override = settings  # type: ignore[attr-defined]
        log.info("vault.secrets.loaded", secret_count=len(vault_secrets))
    except VaultUnavailableError as exc:
        if settings.strict_boot:
            raise RuntimeError("Vault is required in strict_boot mode") from exc
        log.warning("vault.unavailable", reason=str(exc))

    if settings.database_url:
        init_engine(settings)
    else:
        log.warning("db.engine.skipped", reason="database_url_not_configured")

    embedding_client: AsyncEmbeddingClient | None = None
    try:
        embedding_client = AsyncEmbeddingClient(settings=settings)
        rag_service = RagService(settings=settings, embedding_client=embedding_client)
        set_embedding_client(embedding_client)
        set_rag_service(rag_service)
    except EmbeddingError:
        log.warning("rag.embedding_client.unavailable", reason="azure_openai_not_configured")

    app.state.settings = settings
    app.state.vault = vault
    yield

    await vault.aclose()
    if embedding_client is not None:
        await embedding_client.aclose()
    await dispose_engine()


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is not None:
        get_settings.cache_clear()
        get_settings.override = settings  # type: ignore[attr-defined]

    app = FastAPI(
        title="Maintainer's Copilot API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(api_router)
    return app


app = create_app()
