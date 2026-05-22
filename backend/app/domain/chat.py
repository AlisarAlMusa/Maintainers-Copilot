from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=8000)
    conversation_id: uuid.UUID | None = None
    # Optional: paste the raw GitHub issue body to include as extra context
    issue_text: str | None = Field(default=None, max_length=32000)


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: uuid.UUID
    answer: str
    tools_used: list[str]
    trace_id: str | None = None


class ConversationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessageRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    role: str
    content: str
    trace_id: str | None
    created_at: datetime
