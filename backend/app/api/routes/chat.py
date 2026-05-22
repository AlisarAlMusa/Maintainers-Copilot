from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.domain.chat import ChatRequest, ChatResponse, ConversationSummary, MessageRead
from app.domain.errors import NotFoundError
from app.infra.dependencies import get_chat_service, get_db_conn
from app.infra.models import ConversationModel, MessageModel, UserModel
from app.infra.session import get_async_session
from app.repositories import conversation_repository, message_repository
from app.services.auth_service import current_active_user
from app.services.chat_service import ChatService

router = APIRouter()


def _to_conversation_summary(conv: ConversationModel) -> ConversationSummary:
    return ConversationSummary(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def _to_message_read(msg: MessageModel) -> MessageRead:
    return MessageRead(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        trace_id=msg.trace_id,
        created_at=msg.created_at,
    )


@router.post("/messages", response_model=ChatResponse)
async def send_message(
    body: ChatRequest,
    user: UserModel = Depends(current_active_user),
    chat_service: ChatService = Depends(get_chat_service),
    conn: AsyncConnection = Depends(get_db_conn),
    session: AsyncSession = Depends(get_async_session),
) -> ChatResponse:
    return await chat_service.handle_message(body, user, conn, session)


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[ConversationSummary]:
    convs = await conversation_repository.list_conversations(session, user.id)
    return [_to_conversation_summary(c) for c in convs]


@router.post("/conversations", response_model=ConversationSummary, status_code=201)
async def create_conversation(
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ConversationSummary:
    conv = await conversation_repository.create_conversation(session, user.id)
    await session.commit()
    return _to_conversation_summary(conv)


@router.get("/conversations/{conversation_id}", response_model=list[MessageRead])
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[MessageRead]:
    conv = await conversation_repository.get_conversation(session, conversation_id, user.id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    msgs = await message_repository.get_messages(session, conversation_id)
    return [_to_message_read(m) for m in msgs]


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: uuid.UUID,
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> None:
    deleted = await conversation_repository.delete_conversation(session, conversation_id, user.id)
    if not deleted:
        raise NotFoundError("Conversation not found.")
    await session.commit()
