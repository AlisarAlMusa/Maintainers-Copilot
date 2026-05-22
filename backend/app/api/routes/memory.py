from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.domain.errors import NotFoundError
from app.domain.memory import MemoryRead, MemorySearchRequest
from app.infra.dependencies import get_db_conn, get_memory_service
from app.infra.models import MemoryModel, UserModel
from app.infra.session import get_async_session
from app.repositories import memory_repository
from app.services.auth_service import current_active_user
from app.services.memory_service import MemoryService

router = APIRouter()


def _to_memory_read(mem: MemoryModel) -> MemoryRead:
    return MemoryRead(
        id=mem.id,
        content=mem.content,
        memory_type=mem.memory_type,
        source_conversation_id=mem.source_conversation_id,
        created_at=mem.created_at,
    )


@router.get("", response_model=list[MemoryRead])
async def list_memories(
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[MemoryRead]:
    mems = await memory_repository.list_memories(session, user.id)
    return [_to_memory_read(m) for m in mems]


@router.post("/search", response_model=list[MemoryRead])
async def search_memories(
    body: MemorySearchRequest,
    user: UserModel = Depends(current_active_user),
    memory_service: MemoryService = Depends(get_memory_service),
    conn: AsyncConnection = Depends(get_db_conn),
) -> list[MemoryRead]:
    rows = await memory_service.search_relevant(
        owner_id=user.id, query=body.query, conn=conn, top_k=body.top_k
    )
    return [
        MemoryRead(
            id=r["id"],
            content=r["content"],
            memory_type=r["memory_type"],
            source_conversation_id=r.get("source_conversation_id"),
            created_at=r["created_at"],
        )
        for r in rows
    ]


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: uuid.UUID,
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> None:
    deleted = await memory_repository.delete_memory(session, memory_id, user.id)
    if not deleted:
        raise NotFoundError("Memory not found.")
    await session.commit()
