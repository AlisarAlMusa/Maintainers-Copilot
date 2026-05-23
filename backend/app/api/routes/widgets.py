"""Widget routes — admin CRUD + public config + public chat (no JWT)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.domain.chat import ChatRequest
from app.domain.errors import NotFoundError, PermissionDeniedError, ValidationDomainError
from app.domain.widget import (
    WidgetChatRequest,
    WidgetChatResponse,
    WidgetCreate,
    WidgetPublicConfig,
    WidgetRead,
    WidgetUpdate,
)
from app.infra.dependencies import get_chat_service, get_db_conn
from app.infra.models import UserModel, WidgetModel
from app.infra.session import get_async_session
from app.repositories import widget_repository
from app.services.auth_service import current_active_user
from app.services.chat_service import ChatService


# Two routers: one admin-only at /v1/admin/widgets, one public at /v1/widgets
admin_router = APIRouter()
public_router = APIRouter()


def _to_read(w: WidgetModel) -> WidgetRead:
    return WidgetRead(
        id=w.id,
        public_widget_id=w.public_widget_id,
        name=w.name,
        greeting=w.greeting,
        theme_color=w.theme_color,
        position=w.position,
        allowed_origins=list(w.allowed_origins or []),
        enabled_tools=list(w.enabled_tools or []),
        is_active=w.is_active,
        created_at=w.created_at,
        updated_at=w.updated_at,
    )


def _to_public(w: WidgetModel) -> WidgetPublicConfig:
    return WidgetPublicConfig(
        public_widget_id=w.public_widget_id,
        name=w.name,
        greeting=w.greeting,
        theme_color=w.theme_color,
        position=w.position,
        enabled_tools=list(w.enabled_tools or []),
    )


# ─── Admin routes ──────────────────────────────────────────────────────────


@admin_router.get("", response_model=list[WidgetRead])
async def list_widgets(
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[WidgetRead]:
    if user.role != "admin" and not user.is_superuser:
        raise PermissionDeniedError("Admin role required.")
    widgets = await widget_repository.list_widgets(session)
    return [_to_read(w) for w in widgets]


@admin_router.post("", response_model=WidgetRead, status_code=201)
async def create_widget(
    body: WidgetCreate,
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> WidgetRead:
    if user.role != "admin" and not user.is_superuser:
        raise PermissionDeniedError("Admin role required.")
    widget = await widget_repository.create_widget(
        session,
        name=body.name,
        greeting=body.greeting,
        theme_color=body.theme_color,
        position=body.position,
        allowed_origins=body.allowed_origins,
        enabled_tools=body.enabled_tools,
        created_by=user.id,
    )
    await session.commit()
    return _to_read(widget)


@admin_router.patch("/{widget_id}", response_model=WidgetRead)
async def update_widget(
    widget_id: uuid.UUID,
    body: WidgetUpdate,
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> WidgetRead:
    if user.role != "admin" and not user.is_superuser:
        raise PermissionDeniedError("Admin role required.")
    updates = body.model_dump(exclude_unset=True)
    widget = await widget_repository.update_widget(session, widget_id, updates)
    if widget is None:
        raise NotFoundError("Widget not found.")
    await session.commit()
    return _to_read(widget)


@admin_router.delete("/{widget_id}", status_code=204)
async def delete_widget(
    widget_id: uuid.UUID,
    user: UserModel = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> None:
    if user.role != "admin" and not user.is_superuser:
        raise PermissionDeniedError("Admin role required.")
    deleted = await widget_repository.delete_widget(session, widget_id)
    if not deleted:
        raise NotFoundError("Widget not found.")
    await session.commit()


# ─── Public routes (no auth) ───────────────────────────────────────────────


def _check_origin(request: Request, widget: WidgetModel) -> None:
    """Reject requests whose Origin is not in the widget's allowlist.

    Empty allowlist = open (development convenience). In production the admin
    must add the host's origin explicitly.
    """
    allowed = list(widget.allowed_origins or [])
    if not allowed:
        return  # open
    origin = request.headers.get("origin") or request.headers.get("referer", "")
    if not origin:
        raise PermissionDeniedError("Origin header is required for this widget.")
    if not any(origin.startswith(a) for a in allowed):
        raise PermissionDeniedError(f"Origin {origin} is not allowed for this widget.")


@public_router.get("/{public_widget_id}/config", response_model=WidgetPublicConfig)
async def get_widget_config(
    public_widget_id: str,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
) -> WidgetPublicConfig:
    widget = await widget_repository.get_widget_by_public_id(session, public_widget_id)
    if widget is None or not widget.is_active:
        raise NotFoundError("Widget not found.")
    _check_origin(request, widget)
    return _to_public(widget)


@public_router.post("/{public_widget_id}/chat", response_model=WidgetChatResponse)
async def widget_chat(
    public_widget_id: str,
    body: WidgetChatRequest,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    conn: AsyncConnection = Depends(get_db_conn),
    chat_service: ChatService = Depends(get_chat_service),
) -> WidgetChatResponse:
    widget = await widget_repository.get_widget_by_public_id(session, public_widget_id)
    if widget is None or not widget.is_active:
        raise NotFoundError("Widget not found.")
    _check_origin(request, widget)

    # Widget chat needs an owner. Use the widget creator as the conversation owner
    # so messages/memories don't leak across maintainers.
    owner_id = widget.created_by
    if owner_id is None:
        raise ValidationDomainError("Widget has no owner; ask an admin to recreate it.")

    # Build a stub user for the chat_service call
    owner = await session.get(UserModel, owner_id)
    if owner is None:
        raise ValidationDomainError("Widget owner no longer exists.")

    chat_req = ChatRequest(message=body.message, conversation_id=body.conversation_id)
    result = await chat_service.handle_message(chat_req, owner, conn, session)
    return WidgetChatResponse(
        conversation_id=result.conversation_id,
        answer=result.answer,
        tools_used=result.tools_used,
        trace_id=result.trace_id,
    )
