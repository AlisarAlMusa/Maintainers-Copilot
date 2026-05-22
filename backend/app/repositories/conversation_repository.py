from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.infra.models import ConversationModel


async def create_conversation(
    session: AsyncSession,
    owner_id: uuid.UUID,
    title: str | None = None,
) -> ConversationModel:
    conv = ConversationModel(id=uuid.uuid4(), owner_id=owner_id, title=title)
    session.add(conv)
    await session.flush()
    await session.refresh(conv)
    return conv


async def get_conversation(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> ConversationModel | None:
    result = await session.execute(
        select(ConversationModel).where(
            ConversationModel.id == conversation_id,
            ConversationModel.owner_id == owner_id,
        )
    )
    return result.scalar_one_or_none()


async def list_conversations(
    session: AsyncSession,
    owner_id: uuid.UUID,
) -> list[ConversationModel]:
    result = await session.execute(
        select(ConversationModel)
        .where(ConversationModel.owner_id == owner_id)
        .order_by(ConversationModel.updated_at.desc())
    )
    return list(result.scalars().all())


async def delete_conversation(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> bool:
    conv = await get_conversation(session, conversation_id, owner_id)
    if conv is None:
        return False
    await session.delete(conv)
    await session.flush()
    return True


async def touch_conversation(session: AsyncSession, conversation_id: uuid.UUID) -> None:
    await session.execute(
        update(ConversationModel)
        .where(ConversationModel.id == conversation_id)
        .values(updated_at=func.now())
    )
