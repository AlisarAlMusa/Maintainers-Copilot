"""ChatService — orchestrates conversations, memory, and tool execution."""
from __future__ import annotations

import uuid
from pathlib import Path

import structlog
import structlog.contextvars
from opentelemetry import trace

from app.infra.span_logger import SpanLogger, init_request
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.domain.chat import ChatRequest, ChatResponse, RetrievedChunkPreview
from app.infra.models import UserModel
from app.infra.redaction import redact
from app.repositories import conversation_repository, message_repository
from app.services.memory_service import MemoryService
from app.services.model_server_client import ModelServerClient
from app.services.rag_service import RagService
from app.services.tool_orchestrator import ToolOrchestrator
from app.tools.context import ToolContext

log = structlog.get_logger(__name__)
tracer = trace.get_tracer(__name__)

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


def _load_system_prompt() -> str:
    path = _PROMPTS_DIR / "system_prompt.md"
    return path.read_text(encoding="utf-8")


class ChatService:
    def __init__(
        self,
        orchestrator: ToolOrchestrator,
        memory_service: MemoryService,
        model_server_client: ModelServerClient,
        rag_service: RagService,
        span_logger: SpanLogger | None = None,
    ) -> None:
        self._orchestrator = orchestrator
        self._memory_service = memory_service
        self._model_server_client = model_server_client
        self._rag_service = rag_service
        self._span_logger = span_logger
        self._system_prompt = _load_system_prompt()

    async def handle_message(
        self,
        request: ChatRequest,
        user: UserModel,
        conn: AsyncConnection,
        session: AsyncSession,
    ) -> ChatResponse:
        init_request()  # open per-request log buffer for MinIO flush
        with tracer.start_as_current_span("chat.handle_message") as span:
            span.set_attribute("user_id", str(user.id))
            span_ctx = span.get_span_context()
            _trace_id = format(span_ctx.trace_id, "032x") if span_ctx.is_valid else None
            structlog.contextvars.bind_contextvars(trace_id=_trace_id, user_id=str(user.id))

            # 1. Get or create conversation
            if request.conversation_id:
                conv = await conversation_repository.get_conversation(
                    session, request.conversation_id, user.id
                )
                if conv is None:
                    from app.domain.errors import NotFoundError
                    raise NotFoundError("Conversation not found.")
            else:
                conv = await conversation_repository.create_conversation(
                    session, user.id, title=None
                )
                await session.commit()

            span.set_attribute("conversation_id", str(conv.id))

            # 2. Fetch short-term context from Redis
            short_term = await self._memory_service.get_context(conv.id)

            # 3. Fetch relevant long-term memories
            long_term_hits = await self._memory_service.search_relevant(
                owner_id=user.id,
                query=request.message,
                conn=conn,
                top_k=3,
            )

            # 4. Build messages list
            messages: list[dict] = [{"role": "system", "content": self._system_prompt}]

            if long_term_hits:
                memory_block = "\n".join(f"- {h['content']}" for h in long_term_hits)
                messages.append(
                    {
                        "role": "system",
                        "content": f"Relevant memories from past conversations:\n{memory_block}",
                    }
                )

            messages.extend(short_term)

            # Include optional pasted issue text in the user message
            user_content = request.message
            if request.issue_text:
                user_content = f"{user_content}\n\n<issue>\n{request.issue_text}\n</issue>"

            messages.append({"role": "user", "content": redact(user_content)})

            # 5. Run the tool-calling orchestrator
            context = ToolContext(
                model_server_client=self._model_server_client,
                rag_service=self._rag_service,
                memory_service=self._memory_service,
                db_conn=conn,
                db_session=session,
                owner_id=user.id,
                conversation_id=conv.id,
                tracer=tracer,
            )
            result = await self._orchestrator.run(messages, context)

            # 6. Persist messages to DB
            await message_repository.save_message(
                session=session,
                conversation_id=conv.id,
                role="user",
                content=redact(user_content),
                trace_id=result.trace_id,
            )
            await message_repository.save_message(
                session=session,
                conversation_id=conv.id,
                role="assistant",
                content=redact(result.answer),
                trace_id=result.trace_id,
            )

            # 7. Push to Redis short-term context
            await self._memory_service.push_context(conv.id, "user", user_content)
            await self._memory_service.push_context(conv.id, "assistant", result.answer)

            # 8. Update conversation timestamp and commit
            await conversation_repository.touch_conversation(session, conv.id)
            await session.commit()

            structlog.contextvars.unbind_contextvars("trace_id", "user_id")
            log.info(
                "chat.response",
                conversation_id=str(conv.id),
                tools_used=result.tools_used,
                trace_id=result.trace_id,
                answer=redact(result.answer),
            )

            if self._span_logger and result.trace_id:
                await self._span_logger.flush(result.trace_id)

            chunks_raw = context.artifacts.get("retrieved_chunks") or []
            retrieved_chunks = [
                RetrievedChunkPreview(
                    rank=c.get("rank") or (i + 1),
                    url=c.get("url") or "",
                    label=c.get("label"),
                    rerank_score=c.get("rerank_score"),
                    preview=redact(c.get("preview") or ""),
                )
                for i, c in enumerate(chunks_raw)
            ]

            return ChatResponse(
                conversation_id=conv.id,
                answer=result.answer,
                tools_used=result.tools_used,
                trace_id=result.trace_id,
                retrieved_chunks=retrieved_chunks,
                classification=context.artifacts.get("classification"),
                entities=context.artifacts.get("entities"),
            )
