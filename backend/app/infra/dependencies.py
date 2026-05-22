from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncConnection

from app.infra.config import Settings
from app.infra.config import get_settings as cached_settings
from app.infra.db import get_conn
from app.infra.embedding import AsyncEmbeddingClient
from app.services.model_server_client import ModelServerClient
from app.services.rag_service import RagService

if TYPE_CHECKING:
    from app.infra.redis import RedisClient
    from app.infra.span_logger import SpanLogger
    from app.services.chat_service import ChatService
    from app.services.memory_service import MemoryService

# ── Singletons set during lifespan ────────────────────────────────────────────

_embedding_client: AsyncEmbeddingClient | None = None
_rag_service: RagService | None = None
_redis_client: "RedisClient | None" = None
_memory_service: "MemoryService | None" = None
_chat_service: "ChatService | None" = None
_span_logger: "SpanLogger | None" = None


def set_embedding_client(client: AsyncEmbeddingClient) -> None:
    global _embedding_client
    _embedding_client = client


def set_rag_service(service: RagService) -> None:
    global _rag_service
    _rag_service = service


def set_redis_client(client: "RedisClient") -> None:
    global _redis_client
    _redis_client = client


def set_memory_service(service: "MemoryService") -> None:
    global _memory_service
    _memory_service = service


def set_chat_service(service: "ChatService") -> None:
    global _chat_service
    _chat_service = service


def set_span_logger(logger: "SpanLogger") -> None:
    global _span_logger
    _span_logger = logger


def get_span_logger_singleton() -> "SpanLogger | None":
    return _span_logger


# ── Singleton accessors (not FastAPI deps — used by route helpers) ────────────

def get_memory_service_singleton() -> "MemoryService":
    if _memory_service is None:
        raise RuntimeError("MemoryService not initialised")
    return _memory_service


def get_chat_service_singleton() -> "ChatService":
    if _chat_service is None:
        raise RuntimeError("ChatService not initialised")
    return _chat_service


# ── FastAPI dependencies ───────────────────────────────────────────────────────

async def get_settings() -> Settings:
    return cached_settings()


async def get_db_conn() -> AsyncGenerator[AsyncConnection, None]:
    async for conn in get_conn():
        yield conn


async def get_embedding_client() -> AsyncEmbeddingClient:
    if _embedding_client is None:
        raise RuntimeError("Embedding client not initialised")
    return _embedding_client


async def get_rag_service() -> RagService:
    if _rag_service is None:
        raise RuntimeError("RAG service not initialised")
    return _rag_service


async def get_model_server_client() -> ModelServerClient:
    return ModelServerClient(settings=cached_settings())


async def get_redis_client() -> "RedisClient":
    if _redis_client is None:
        raise RuntimeError("Redis client not initialised")
    return _redis_client


async def get_memory_service() -> "MemoryService":
    return get_memory_service_singleton()


async def get_chat_service() -> "ChatService":
    return get_chat_service_singleton()
