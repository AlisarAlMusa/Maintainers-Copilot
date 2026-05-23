"""Widget repository — SQL access for widget configuration."""
from __future__ import annotations

import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.models import WidgetModel


def _gen_public_id() -> str:
    return f"wid_{secrets.token_urlsafe(12)}"


async def create_widget(
    session: AsyncSession,
    *,
    name: str,
    greeting: str | None,
    theme_color: str,
    position: str,
    allowed_origins: list[str],
    enabled_tools: list[str],
    created_by: uuid.UUID,
) -> WidgetModel:
    widget = WidgetModel(
        id=uuid.uuid4(),
        public_widget_id=_gen_public_id(),
        name=name,
        greeting=greeting,
        theme_color=theme_color,
        position=position,
        allowed_origins=allowed_origins,
        enabled_tools=enabled_tools,
        is_active=True,
        created_by=created_by,
    )
    session.add(widget)
    await session.flush()
    await session.refresh(widget)
    return widget


async def list_widgets(session: AsyncSession) -> list[WidgetModel]:
    result = await session.execute(
        select(WidgetModel).order_by(WidgetModel.created_at.desc())
    )
    return list(result.scalars().all())


async def get_widget_by_id(session: AsyncSession, widget_id: uuid.UUID) -> WidgetModel | None:
    return (await session.execute(
        select(WidgetModel).where(WidgetModel.id == widget_id)
    )).scalar_one_or_none()


async def get_widget_by_public_id(session: AsyncSession, public_id: str) -> WidgetModel | None:
    return (await session.execute(
        select(WidgetModel).where(WidgetModel.public_widget_id == public_id)
    )).scalar_one_or_none()


async def update_widget(
    session: AsyncSession,
    widget_id: uuid.UUID,
    updates: dict,
) -> WidgetModel | None:
    widget = await get_widget_by_id(session, widget_id)
    if widget is None:
        return None
    for k, v in updates.items():
        if v is not None:
            setattr(widget, k, v)
    await session.flush()
    await session.refresh(widget)
    return widget


async def delete_widget(session: AsyncSession, widget_id: uuid.UUID) -> bool:
    widget = await get_widget_by_id(session, widget_id)
    if widget is None:
        return False
    await session.delete(widget)
    await session.flush()
    return True
