from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncConnection

from app.infra.config import Settings
from app.infra.config import get_settings as cached_settings
from app.infra.db import get_conn
from app.infra.embedding import AsyncEmbeddingClient
from app.services.model_server_client import ModelServerClient
from app.services.rag_service import RagService

_embedding_client: AsyncEmbeddingClient | None = None
_rag_service: RagService | None = None


def set_embedding_client(client: AsyncEmbeddingClient) -> None:
    global _embedding_client
    _embedding_client = client


def set_rag_service(service: RagService) -> None:
    global _rag_service
    _rag_service = service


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
