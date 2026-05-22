from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)
    memory_type: str = "semantic"
    source_conversation_id: uuid.UUID | None = None


class MemoryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    content: str
    memory_type: str
    source_conversation_id: uuid.UUID | None
    created_at: datetime


class MemorySearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
