"""Tool: rag_search — search project docs and resolved issues for relevant context."""
from __future__ import annotations

import structlog
from pydantic import BaseModel, Field

from app.domain.rag import RagPipeline, RagQueryRequest, RetrievalFilters
from app.domain.tools import ToolClassifyRequest, ToolNerRequest
from app.tools.context import ToolContext

log = structlog.get_logger(__name__)

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "rag_search",
        "description": (
            "Search project documentation and resolved GitHub issues for context relevant to "
            "the current question. Returns the top matching passages."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query, ideally enriched with entity names",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of results to return (default 5)",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
}


class RagArgs(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


async def _enrich(query: str, ctx: ToolContext) -> tuple[list[str], list[str], str | None]:
    """Return (ner_entities, conversation_context) to feed the query rewriter.

    Calls classify + NER in parallel so the rewriter gets the issue type label
    as well as extracted technical entities (libraries, versions, error names).
    Falls back to empty lists on any error — the rewriter degrades gracefully.
    """
    import asyncio

    async def _classify() -> str | None:
        with ctx.tracer.start_as_current_span("rag_search.classify") as span:
            try:
                words = query.split()
                title = " ".join(words[:6])
                body = " ".join(words[6:]) if len(words) > 6 else title
                resp = await ctx.model_server_client.classify(
                    ToolClassifyRequest(title=title, body=body)
                )
                span.set_attribute("label", resp.label)
                span.set_attribute("confidence", resp.confidence)
                return resp.label
            except Exception as exc:
                span.set_attribute("error", str(exc))
                return None

    async def _ner() -> list[str]:
        with ctx.tracer.start_as_current_span("rag_search.ner") as span:
            try:
                resp = await ctx.model_server_client.extract_entities(
                    ToolNerRequest(text=query)
                )
                entity_texts = [e.text for e in resp.entities]
                span.set_attribute("entity_count", len(entity_texts))
                span.set_attribute("entities", ", ".join(entity_texts[:10]))
                return entity_texts
            except Exception as exc:
                span.set_attribute("error", str(exc))
                return []

    async def _context() -> list[str]:
        with ctx.tracer.start_as_current_span("rag_search.context") as span:
            try:
                msgs = await ctx.memory_service.get_context(ctx.conversation_id)
                recent = [m["content"] for m in msgs[-4:]]
                span.set_attribute("context_messages", len(recent))
                return recent
            except Exception as exc:
                span.set_attribute("error", str(exc))
                return []

    label, entity_texts, context_msgs = await asyncio.gather(
        _classify(), _ner(), _context()
    )

    # Prepend the issue type as a synthetic entity so the rewriter knows the intent
    entities: list[str] = []
    if label:
        entities.append(f"issue_type:{label}")
    entities.extend(entity_texts)

    # Guarantee rewrite always fires: if nothing was extracted, use the raw query as
    # context so _maybe_rewrite has something to work with instead of skipping.
    if not entities and not context_msgs:
        context_msgs = [query]

    log.info("rag_search.enriched", issue_label=label, entities=entities, context_turns=len(context_msgs))
    return entities, context_msgs, label


async def execute(args: RagArgs, ctx: ToolContext) -> str:
    try:
        with ctx.tracer.start_as_current_span("rag_search.enrich") as span:
            ner_entities, conversation_context, issue_label = await _enrich(args.query, ctx)
            span.set_attribute("issue_label", issue_label or "unknown")
            span.set_attribute("entity_count", len(ner_entities))

        request = RagQueryRequest(
            query=args.query,
            top_k=args.top_k,
            pipeline=RagPipeline.HYBRID_REWRITE_RERANK,
            filters=RetrievalFilters(issue_canonical_label=issue_label),
            ner_entities=ner_entities,
            conversation_context=conversation_context,
        )
        response = await ctx.rag_service.retrieve(request, ctx.db_conn)

        if not response.documents:
            return "No relevant documents found."

        # Stash structured chunks for the chat client (evidence panel)
        ctx.artifacts.setdefault("retrieved_chunks", [])
        ctx.artifacts["retrieved_chunks"].extend(
            {
                "rank": doc.rank,
                "url": doc.source_url,
                "label": doc.canonical_label,
                "rerank_score": doc.rerank_score,
                "preview": (
                    doc.maintainer_answer or doc.issue_body or doc.doc_content or ""
                )[:400],
            }
            for doc in response.documents
        )
        ctx.artifacts["rewritten_query"] = response.rewritten_query

        parts: list[str] = []
        if response.rewritten_query and response.rewritten_query != args.query:
            parts.append(f"[Rewritten query: {response.rewritten_query}]")

        for i, doc in enumerate(response.documents, 1):
            # Prefer maintainer answer, then issue body, then doc content
            content = doc.maintainer_answer or doc.issue_body or doc.doc_content or ""
            if not content:
                continue
            label = f" [{doc.canonical_label}]" if doc.canonical_label else ""
            parts.append(f"Result {i}{label} ({doc.source_url}):\n{content[:800]}")

        return "\n\n".join(parts) if parts else "No relevant content found."
    except Exception as exc:
        return f"[tool_error] rag_search failed: {exc}"
