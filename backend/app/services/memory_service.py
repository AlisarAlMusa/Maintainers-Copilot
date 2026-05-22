from __future__ import annotations

import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.infra.embedding import AsyncEmbeddingClient
from app.infra.models import MemoryModel
from app.infra.redaction import redact
from app.infra.redis import RedisClient
from app.repositories import memory_repository

log = structlog.get_logger(__name__)

_SHORT_TERM_KEY = "conv:{conversation_id}:context"


class MemoryService:
    def __init__(
        self,
        redis: RedisClient,
        embedding_client: AsyncEmbeddingClient,
        ttl_seconds: int = 3600,
        max_messages: int = 20,
    ) -> None:
        self._redis = redis
        self._embedding_client = embedding_client
        self._ttl = ttl_seconds
        self._max = max_messages

    # ── Short-term memory (Redis) ─────────────────────────────────────────────

    def _ctx_key(self, conversation_id: uuid.UUID) -> str:
        return _SHORT_TERM_KEY.format(conversation_id=conversation_id)

    async def get_context(self, conversation_id: uuid.UUID) -> list[dict]:
        """Return recent messages for this conversation from Redis."""
        messages = await self._redis.get_json(self._ctx_key(conversation_id))
        return messages or []

    async def push_context(self, conversation_id: uuid.UUID, role: str, content: str) -> None:
        """Append a message to the short-term context, enforcing the max cap."""
        messages = await self.get_context(conversation_id)
        messages.append({"role": role, "content": redact(content)})
        if len(messages) > self._max:
            messages = messages[-self._max :]
        await self._redis.set_json(self._ctx_key(conversation_id), messages, ttl=self._ttl)

    async def clear_context(self, conversation_id: uuid.UUID) -> None:
        await self._redis.delete(self._ctx_key(conversation_id))

    # ── Long-term memory (pgvector) ───────────────────────────────────────────

    async def write_long_term(
        self,
        owner_id: uuid.UUID,
        content: str,
        session: AsyncSession,
        source_conversation_id: uuid.UUID | None = None,
        memory_type: str = "semantic",
    ) -> MemoryModel:
        """Redact, embed, and persist a long-term memory. Writes an audit log row."""
        safe_content = redact(content)

        embedding_list: list[float] | None = None
        try:
            embedding_list = await self._embedding_client.embed_query(safe_content)
        except Exception as exc:
            log.warning("memory.embed.failed", exc=str(exc))

        mem = await memory_repository.save_memory(
            session=session,
            owner_id=owner_id,
            content=safe_content,
            embedding_list=embedding_list,
            memory_type=memory_type,
            source_conversation_id=source_conversation_id,
        )

        # Audit log: actor, action, target
        import sqlalchemy as sa
        await session.execute(
            sa.text(
                "INSERT INTO audit_log (actor, action, target) VALUES (:actor, :action, :target)"
            ),
            {"actor": str(owner_id), "action": "memory_write", "target": str(mem.id)},
        )

        log.info("memory.written", memory_id=str(mem.id), owner_id=str(owner_id))
        return mem

    async def search_relevant(
        self,
        owner_id: uuid.UUID,
        query: str,
        conn: AsyncConnection,
        top_k: int = 5,
    ) -> list[dict]:
        """Embed the query and return the top-k relevant long-term memories."""
        try:
            q_embedding = await self._embedding_client.embed_query(query)
        except Exception as exc:
            log.warning("memory.search.embed.failed", exc=str(exc))
            return []

        return await memory_repository.semantic_search(
            conn=conn,
            owner_id=owner_id,
            query_embedding=q_embedding,
            top_k=top_k,
        )
