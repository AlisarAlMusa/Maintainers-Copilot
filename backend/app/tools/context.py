from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

if TYPE_CHECKING:
    from app.services.memory_service import MemoryService
    from app.services.model_server_client import ModelServerClient
    from app.services.rag_service import RagService


@dataclass
class ToolContext:
    model_server_client: ModelServerClient
    rag_service: RagService
    memory_service: MemoryService
    db_conn: AsyncConnection
    db_session: AsyncSession
    owner_id: uuid.UUID
    conversation_id: uuid.UUID
    tracer: trace.Tracer
    # Tools write structured side-channel data here so ChatService can surface it
    # in the response (retrieved chunks, classifier label, NER entities, etc.).
    artifacts: dict[str, Any] = field(default_factory=dict)
