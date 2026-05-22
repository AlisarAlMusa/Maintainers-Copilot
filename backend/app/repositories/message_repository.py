from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.models import MessageModel


async def save_message(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    tool_calls: Any | None = None,
    tool_call_id: str | None = None,
    trace_id: str | None = None,
) -> MessageModel:
    msg = MessageModel(
        id=uuid.uuid4(),
        conversation_id=conversation_id,
        role=role,
        content=content,
        tool_calls=tool_calls,
        tool_call_id=tool_call_id,
        trace_id=trace_id,
    )
    session.add(msg)
    await session.flush()
    await session.refresh(msg)
    return msg


async def get_messages(
    session: AsyncSession,
    conversation_id: uuid.UUID,
) -> list[MessageModel]:
    result = await session.execute(
        select(MessageModel)
        .where(MessageModel.conversation_id == conversation_id)
        .order_by(MessageModel.created_at.asc())
    )
    return list(result.scalars().all())
