from __future__ import annotations

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.infra.models import MemoryModel


def _vec_literal(embedding_list: list[float]) -> str:
    """Format a float list as a pgvector literal string, e.g. '[0.1,0.2,...]'"""
    return "[" + ",".join(str(v) for v in embedding_list) + "]"


async def save_memory(
    session: AsyncSession,
    owner_id: uuid.UUID,
    content: str,
    embedding_list: list[float] | None,
    memory_type: str = "semantic",
    source_conversation_id: uuid.UUID | None = None,
) -> MemoryModel:
    mem = MemoryModel(
        id=uuid.uuid4(),
        owner_id=owner_id,
        memory_type=memory_type,
        content=content,
        source_conversation_id=source_conversation_id,
    )
    session.add(mem)
    await session.flush()
    await session.refresh(mem)

    # Write the pgvector embedding via raw SQL (ORM column is Text placeholder).
    # The vector literal is formatted directly into the SQL string — safe because
    # it contains only floats produced by our embedding model.
    if embedding_list:
        vec_lit = _vec_literal(embedding_list)
        await session.execute(
            sa.text(f"UPDATE memory SET embedding = '{vec_lit}'::vector WHERE id = :id"),
            {"id": mem.id},
        )
    return mem


async def save_memory_raw(
    conn: AsyncConnection,
    owner_id: uuid.UUID,
    content: str,
    embedding_list: list[float] | None,
    memory_type: str = "semantic",
    source_conversation_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Insert a memory row via raw SQL on AsyncConnection.

    Uses the same connection path as semantic_search to avoid asyncpg's
    ::vector cast conflict that breaks AsyncSession.execute().
    """
    mem_id = uuid.uuid4()
    await conn.execute(
        sa.text(
            "INSERT INTO memory (id, owner_id, content, memory_type, source_conversation_id)"
            " VALUES (:id, :owner_id, :content, :memory_type, :source_conv)"
        ),
        {
            "id": mem_id,
            "owner_id": owner_id,
            "content": content,
            "memory_type": memory_type,
            "source_conv": source_conversation_id,
        },
    )
    if embedding_list:
        vec_lit = _vec_literal(embedding_list)
        await conn.execute(
            sa.text(f"UPDATE memory SET embedding = '{vec_lit}'::vector WHERE id = :id"),
            {"id": mem_id},
        )
    await conn.execute(
        sa.text(
            "INSERT INTO audit_log (actor, action, target) VALUES (:actor, :action, :target)"
        ),
        {"actor": str(owner_id), "action": "memory_write", "target": str(mem_id)},
    )
    return mem_id


async def list_memories(
    session: AsyncSession,
    owner_id: uuid.UUID,
) -> list[MemoryModel]:
    result = await session.execute(
        select(MemoryModel)
        .where(
            MemoryModel.owner_id == owner_id,
            MemoryModel.deleted_at.is_(None),
        )
        .order_by(MemoryModel.created_at.desc())
    )
    return list(result.scalars().all())


async def delete_memory(
    session: AsyncSession,
    memory_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> bool:
    result = await session.execute(
        select(MemoryModel).where(
            MemoryModel.id == memory_id,
            MemoryModel.owner_id == owner_id,
            MemoryModel.deleted_at.is_(None),
        )
    )
    mem = result.scalar_one_or_none()
    if mem is None:
        return False
    mem.deleted_at = datetime.now(timezone.utc)
    await session.flush()
    return True


async def semantic_search(
    conn: AsyncConnection,
    owner_id: uuid.UUID,
    query_embedding: list[float],
    top_k: int = 5,
) -> list[dict]:
    """Return the top-k memories ranked by cosine similarity using pgvector.

    The vector literal is inlined into the SQL string (not a bind parameter)
    because asyncpg's parameter parser conflicts with PostgreSQL's :: cast syntax.
    The values are floats from our embedding model so this is safe.
    """
    vec_lit = _vec_literal(query_embedding)
    rows = await conn.execute(
        sa.text(
            f"""
            SELECT id, content, memory_type, source_conversation_id, created_at,
                   1 - (embedding <=> '{vec_lit}'::vector) AS score
            FROM memory
            WHERE owner_id = :owner_id
              AND deleted_at IS NULL
              AND embedding IS NOT NULL
            ORDER BY embedding <=> '{vec_lit}'::vector
            LIMIT :top_k
            """
        ),
        {"owner_id": owner_id, "top_k": top_k},
    )
    return [dict(row._mapping) for row in rows]
