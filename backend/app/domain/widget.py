"""Widget configuration domain models."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class WidgetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    greeting: str | None = Field(default=None, max_length=500)
    theme_color: str = Field(default="#2F81F7", pattern=r"^#[0-9A-Fa-f]{6}$")
    position: str = Field(default="bottom-right")
    allowed_origins: list[str] = Field(default_factory=list)
    enabled_tools: list[str] = Field(
        default_factory=lambda: ["classify_issue", "extract_entities", "rag_search"]
    )


class WidgetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    greeting: str | None = Field(default=None, max_length=500)
    theme_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    position: str | None = None
    allowed_origins: list[str] | None = None
    enabled_tools: list[str] | None = None
    is_active: bool | None = None


class WidgetRead(BaseModel):
    """Admin view — full widget config."""
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    public_widget_id: str
    name: str
    greeting: str | None
    theme_color: str
    position: str
    allowed_origins: list[str]
    enabled_tools: list[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WidgetPublicConfig(BaseModel):
    """Public view — what the widget itself fetches at load time. No secrets, no admin fields."""
    model_config = ConfigDict(extra="forbid")

    public_widget_id: str
    name: str
    greeting: str | None
    theme_color: str
    position: str
    enabled_tools: list[str]


class WidgetChatRequest(BaseModel):
    """Anonymous chat request from the embedded widget."""
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=8000)
    conversation_id: uuid.UUID | None = None


class WidgetChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: uuid.UUID
    answer: str
    tools_used: list[str]
    trace_id: str | None = None
