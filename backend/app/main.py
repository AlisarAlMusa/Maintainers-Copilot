from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.exception_handlers import register_exception_handlers
from app.api.router import api_router
from app.infra.config import Settings, get_settings
from app.infra.db import dispose_engine, init_engine
from app.infra.dependencies import (
    set_chat_service,
    set_embedding_client,
    set_memory_service,
    set_rag_service,
    set_redis_client,
    set_span_logger,
)
from app.infra.embedding import AsyncEmbeddingClient, EmbeddingError
from app.infra.logging import configure_logging
from app.infra.session import init_session_factory
from app.infra.tracing import configure_tracing
from app.infra.vault import VaultClient, VaultUnavailableError
from app.services.chat_service import ChatService
from app.services.memory_service import MemoryService
from app.services.model_server_client import ModelServerClient
from app.services.rag_service import RagService
from app.services.tool_orchestrator import ToolOrchestrator

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # ── Phase 1: Bootstrap settings and observability ────────────────────────
    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings, service_name="maintainers-copilot-api")

    # ── Phase 2: Vault secrets ────────────────────────────────────────────────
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

    # ── Phase 3: Database engine + session factory ────────────────────────────
    if settings.database_url:
        init_engine(settings)
        init_session_factory(settings.database_url)
    else:
        log.warning("db.engine.skipped", reason="database_url_not_configured")

    # ── Phase 4: Redis ────────────────────────────────────────────────────────
    redis_client = None
    if settings.redis_url:
        from app.infra.redis import RedisClient

        redis_client = RedisClient(settings.redis_url)
        set_redis_client(redis_client)
        log.info("redis.client.initialized")
    else:
        log.warning("redis.skipped", reason="redis_url_not_configured")

    # ── Phase 5: SpanLogger (MinIO) ───────────────────────────────────────────
    if settings.minio_access_key and settings.minio_secret_key:
        try:
            from app.infra.span_logger import SpanLogger
            span_logger = SpanLogger(
                endpoint=settings.minio_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                bucket=settings.span_logs_bucket,
            )
            set_span_logger(span_logger)
            log.info("span_logger.initialized", bucket=settings.span_logs_bucket)
        except Exception as exc:
            log.warning("span_logger.skipped", reason=str(exc))
    else:
        log.warning("span_logger.skipped", reason="minio_credentials_not_configured")

    # ── Phase 7: RAG / Embedding ──────────────────────────────────────────────
    embedding_client: AsyncEmbeddingClient | None = None
    rag_service: RagService | None = None
    try:
        embedding_client = AsyncEmbeddingClient(settings=settings)
        rag_service = RagService(settings=settings, embedding_client=embedding_client)
        set_embedding_client(embedding_client)
        set_rag_service(rag_service)
    except EmbeddingError:
        log.warning("rag.embedding_client.unavailable", reason="azure_openai_not_configured")

    # ── Phase 8: Memory + Chat services ──────────────────────────────────────
    if redis_client and embedding_client:
        memory_service = MemoryService(
            redis=redis_client,
            embedding_client=embedding_client,
            ttl_seconds=settings.memory_ttl_seconds,
            max_messages=settings.short_term_max_messages,
        )
        set_memory_service(memory_service)

        model_server_client = ModelServerClient(settings=settings)
        orchestrator = ToolOrchestrator(settings=settings)

        from app.infra.dependencies import get_span_logger_singleton
        chat_service = ChatService(
            orchestrator=orchestrator,
            memory_service=memory_service,
            model_server_client=model_server_client,
            rag_service=rag_service,  # type: ignore[arg-type]
            span_logger=get_span_logger_singleton(),
        )
        set_chat_service(chat_service)
        log.info("chat_service.initialized")
    else:
        log.warning(
            "chat_service.skipped",
            reason="redis or embedding client not available",
        )

    app.state.settings = settings
    app.state.vault = vault
    app.state.redis = redis_client

    yield

    # ── Cleanup ───────────────────────────────────────────────────────────────
    await vault.aclose()
    if embedding_client is not None:
        await embedding_client.aclose()
    if redis_client is not None:
        await redis_client.aclose()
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

    # CORS: allow browsers on any localhost port (dev) and any origin reaching the
    # widget endpoints (the per-widget allowlist is enforced inside the widget
    # routes themselves — see `_check_origin` in routes/widgets.py).
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
