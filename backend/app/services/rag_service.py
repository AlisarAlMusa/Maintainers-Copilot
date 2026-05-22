import asyncio
import time

import httpx
import structlog
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncConnection

from app.domain.rag import (
    RagPipeline,
    RagQueryRequest,
    RagQueryResponse,
    RetrievalFilters,
    RetrievedChunk,
    RetrievedDocument,
)
from app.repositories.chunk_repository import ScoredChunk  # noqa: F401 (re-exported for _to_sibling_chunk)
from app.infra.config import Settings
from app.infra.embedding import AsyncEmbeddingClient
from app.repositories.chunk_repository import (
    assemble_retrieved_chunks,
    dense_search,
    fetch_sibling_chunks,
    sparse_search,
)

log = structlog.get_logger(__name__)
_tracer = trace.get_tracer(__name__)

_REWRITE_SYSTEM = (
    "You rewrite search queries for a technical documentation retrieval system. "
    "Return only the rewritten query — no explanation, no quotes."
)
_REWRITE_USER = (
    "Original query: {query}\n"
    "Extracted entities: {entities}\n"
    "Conversation context (last 2 turns): {context}\n\n"
    "Rewrite as a specific, entity-rich search query."
)


class RagService:
    """RAG retrieval with four comparable pipeline variants.

    Variants (controlled by RagQueryRequest.pipeline):
      naive                 dense-only, no rewrite, no rerank
      hybrid                dense+sparse fusion, no rewrite, no rerank
      hybrid_rewrite        dense+sparse, entity-augmented rewrite, no rerank
      hybrid_rewrite_rerank full pipeline (default)

    Every variant emits OpenTelemetry spans and structured logs so the four
    can be compared in Jaeger and MLflow side-by-side.
    """

    def __init__(self, settings: Settings, embedding_client: AsyncEmbeddingClient) -> None:
        self._settings = settings
        self._embedding_client = embedding_client
        self._reranker_url = f"{settings.model_server_url}/rerank"
        self._http = httpx.AsyncClient(timeout=settings.http_timeout_seconds)

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def retrieve(
        self,
        request: RagQueryRequest,
        conn: AsyncConnection,
    ) -> RagQueryResponse:
        dispatch = {
            RagPipeline.NAIVE: self._naive_retrieve,
            RagPipeline.HYBRID: self._hybrid_retrieve,
            RagPipeline.HYBRID_REWRITE: self._hybrid_rewrite_retrieve,
            RagPipeline.HYBRID_REWRITE_RERANK: self._hybrid_rewrite_rerank_retrieve,
        }
        with _tracer.start_as_current_span("rag.retrieve") as span:
            span.set_attribute("rag.pipeline", request.pipeline.value)
            span.set_attribute("rag.query", request.query)
            span.set_attribute("rag.top_k", request.top_k)
            return await dispatch[request.pipeline](request, conn)

    # ------------------------------------------------------------------
    # Variant 1 — naive: dense-only, no rewrite, no rerank
    # ------------------------------------------------------------------

    async def _naive_retrieve(
        self, request: RagQueryRequest, conn: AsyncConnection
    ) -> RagQueryResponse:
        latency: dict[str, float] = {}

        with _tracer.start_as_current_span("rag.embed") as span:
            t0 = time.perf_counter()
            embedding = await self._embedding_client.embed_query(request.query)
            latency["embed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.embed.latency_ms", latency["embed_ms"])

        with _tracer.start_as_current_span("rag.dense_search") as span:
            t0 = time.perf_counter()
            dense_results = await dense_search(conn, embedding, request.top_k, RetrievalFilters())
            latency["dense_search_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.dense_search.results", len(dense_results))

        chunks = assemble_retrieved_chunks(dense_results, [], alpha=1.0)[: request.top_k]
        documents = await self._build_documents(chunks, conn)
        log.info("rag.naive.done", query=request.query, results=len(chunks), **latency)
        return RagQueryResponse(
            documents=documents,
            rewritten_query=None,
            original_query=request.query,
            pipeline=RagPipeline.NAIVE,
            latency_ms=latency,
        )

    # ------------------------------------------------------------------
    # Variant 2 — hybrid: dense+sparse fusion, no rewrite, no rerank
    # ------------------------------------------------------------------

    async def _hybrid_retrieve(
        self, request: RagQueryRequest, conn: AsyncConnection
    ) -> RagQueryResponse:
        latency: dict[str, float] = {}

        with _tracer.start_as_current_span("rag.embed") as span:
            t0 = time.perf_counter()
            embedding, sparse_results = await asyncio.gather(
                self._embedding_client.embed_query(request.query),
                sparse_search(conn, request.query, request.top_k, request.filters),
            )
            latency["embed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.embed.latency_ms", latency["embed_ms"])

        with _tracer.start_as_current_span("rag.dense_search") as span:
            t0 = time.perf_counter()
            dense_results = await dense_search(conn, embedding, request.top_k, request.filters)
            latency["dense_search_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.dense_search.results", len(dense_results))
            span.set_attribute("rag.sparse_search.results", len(sparse_results))

        with _tracer.start_as_current_span("rag.fuse"):
            chunks = assemble_retrieved_chunks(
                dense_results, sparse_results, alpha=self._settings.hybrid_alpha
            )[: request.top_k]
        documents = await self._build_documents(chunks, conn)
        log.info("rag.hybrid.done", query=request.query, results=len(chunks), alpha=self._settings.hybrid_alpha, **latency)
        return RagQueryResponse(
            documents=documents,
            rewritten_query=None,
            original_query=request.query,
            pipeline=RagPipeline.HYBRID,
            latency_ms=latency,
        )

    # ------------------------------------------------------------------
    # Variant 3 — hybrid_rewrite: dense+sparse + rewrite, no rerank
    # ------------------------------------------------------------------

    async def _hybrid_rewrite_retrieve(
        self, request: RagQueryRequest, conn: AsyncConnection
    ) -> RagQueryResponse:
        latency: dict[str, float] = {}

        with _tracer.start_as_current_span("rag.rewrite") as span:
            t0 = time.perf_counter()
            rewritten = await self._maybe_rewrite(
                request.query, request.ner_entities, request.conversation_context
            )
            latency["rewrite_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            search_query = rewritten or request.query
            span.set_attribute("rag.rewrite.applied", rewritten is not None)
            span.set_attribute("rag.rewrite.latency_ms", latency["rewrite_ms"])

        top_n = self._settings.reranker_top_n

        with _tracer.start_as_current_span("rag.embed") as span:
            t0 = time.perf_counter()
            embedding, sparse_results = await asyncio.gather(
                self._embedding_client.embed_query(search_query),
                sparse_search(conn, search_query, top_n, request.filters),
            )
            latency["embed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.embed.latency_ms", latency["embed_ms"])

        with _tracer.start_as_current_span("rag.dense_search") as span:
            t0 = time.perf_counter()
            dense_results = await dense_search(conn, embedding, top_n, request.filters)
            latency["dense_search_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.dense_search.results", len(dense_results))

        with _tracer.start_as_current_span("rag.fuse"):
            chunks = assemble_retrieved_chunks(
                dense_results, sparse_results, alpha=self._settings.hybrid_alpha
            )[: request.top_k]
        documents = await self._build_documents(chunks, conn)
        log.info("rag.hybrid_rewrite.done", query=request.query, rewritten=rewritten, results=len(chunks), **latency)
        return RagQueryResponse(
            documents=documents,
            rewritten_query=rewritten,
            original_query=request.query,
            pipeline=RagPipeline.HYBRID_REWRITE,
            latency_ms=latency,
        )

    # ------------------------------------------------------------------
    # Variant 4 — hybrid_rewrite_rerank: full pipeline
    # ------------------------------------------------------------------

    async def _hybrid_rewrite_rerank_retrieve(
        self, request: RagQueryRequest, conn: AsyncConnection
    ) -> RagQueryResponse:
        latency: dict[str, float] = {}

        with _tracer.start_as_current_span("rag.rewrite") as span:
            t0 = time.perf_counter()
            rewritten = await self._maybe_rewrite(
                request.query, request.ner_entities, request.conversation_context
            )
            latency["rewrite_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            search_query = rewritten or request.query
            span.set_attribute("rag.rewrite.applied", rewritten is not None)
            span.set_attribute("rag.rewrite.latency_ms", latency["rewrite_ms"])

        top_n = self._settings.reranker_top_n

        with _tracer.start_as_current_span("rag.embed") as span:
            t0 = time.perf_counter()
            embedding, sparse_results = await asyncio.gather(
                self._embedding_client.embed_query(search_query),
                sparse_search(conn, search_query, top_n, request.filters),
            )
            latency["embed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.embed.latency_ms", latency["embed_ms"])

        with _tracer.start_as_current_span("rag.dense_search") as span:
            t0 = time.perf_counter()
            dense_results = await dense_search(conn, embedding, top_n, request.filters)
            latency["dense_search_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.dense_search.results", len(dense_results))
            span.set_attribute("rag.sparse_search.results", len(sparse_results))

        with _tracer.start_as_current_span("rag.fuse"):
            fused = assemble_retrieved_chunks(
                dense_results, sparse_results, alpha=self._settings.hybrid_alpha
            )
            candidates = fused[: self._settings.reranker_top_n]

        with _tracer.start_as_current_span("rag.rerank") as span:
            t0 = time.perf_counter()
            reranked = await self._rerank(search_query, candidates)
            latency["rerank_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            span.set_attribute("rag.rerank.latency_ms", latency["rerank_ms"])
            span.set_attribute("rag.rerank.candidates", len(candidates))

        final = reranked[: request.top_k]
        documents = await self._build_documents(final, conn)

        log.info(
            "rag.retrieved_chunks",
            query_original=request.query,
            query_rewritten=rewritten,
            chunks=[
                {
                    "rank": i,
                    "url": c.metadata.source_url,
                    "label": c.metadata.canonical_label,
                    "rerank_score": round(c.rerank_score, 4) if c.rerank_score is not None else None,
                    "fused_score": round(c.fused_score, 4),
                    "preview": c.content[:200],
                }
                for i, c in enumerate(final, 1)
            ],
        )
        log.info("rag.hybrid_rewrite_rerank.done", query=request.query, rewritten=rewritten, results=len(final), **latency)
        return RagQueryResponse(
            documents=documents,
            rewritten_query=rewritten,
            original_query=request.query,
            pipeline=RagPipeline.HYBRID_REWRITE_RERANK,
            latency_ms=latency,
        )

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    async def _maybe_rewrite(
        self, query: str, entities: list[str], context: list[str]
    ) -> str | None:
        """Return rewritten query or None if rewriting was skipped."""
        if not entities and not context:
            return None

        endpoint = self._settings.azure_openai_endpoint
        api_version = self._settings.azure_openai_api_version
        deployment = self._settings.azure_openai_chat_deployment
        api_key = self._settings.azure_openai_api_key

        if not all([endpoint, api_version, deployment, api_key]):
            log.warning("rag.rewrite.skipped", reason="azure_openai_not_configured")
            return None

        url = (
            f"{endpoint.rstrip('/')}/openai/deployments/{deployment}"  # type: ignore[union-attr]
            f"/chat/completions?api-version={api_version}"
        )
        payload = {
            "messages": [
                {"role": "system", "content": _REWRITE_SYSTEM},
                {
                    "role": "user",
                    "content": _REWRITE_USER.format(
                        query=query,
                        entities=", ".join(entities) if entities else "none",
                        context="\n".join(context[-2:]) if context else "none",
                    ),
                },
            ],
            "max_tokens": 128,
            "temperature": 0.0,
        }
        try:
            resp = await self._http.post(
                url, json=payload, headers={"api-key": api_key}  # type: ignore[arg-type]
            )
            resp.raise_for_status()
            rewritten = resp.json()["choices"][0]["message"]["content"].strip()
            log.info("rag.query_rewritten", original=query, rewritten=rewritten)
            return rewritten or None
        except httpx.HTTPError as exc:
            log.warning("rag.rewrite.failed", error=str(exc))
            return None

    async def _rerank(
        self, query: str, chunks: list[RetrievedChunk]
    ) -> list[RetrievedChunk]:
        """Call model-server /rerank. Falls back to fused order on error."""
        if not chunks:
            return chunks

        payload = {
            "query": query,
            "candidates": [{"id": c.id, "content": c.content} for c in chunks],
        }
        try:
            resp = await self._http.post(self._reranker_url, json=payload)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("rag.rerank.failed", error=str(exc), fallback="fused_order")
            return chunks

        results = resp.json()["results"]
        score_by_id = {r["id"]: r["score"] for r in results}
        for chunk in chunks:
            chunk.rerank_score = score_by_id.get(chunk.id)

        return sorted(
            chunks,
            key=lambda c: c.rerank_score if c.rerank_score is not None else -999,
            reverse=True,
        )

    async def _build_documents(
        self,
        ranked: list[RetrievedChunk],
        conn: AsyncConnection,
    ) -> list[RetrievedDocument]:
        """Fetch all chunks per document and return flat {issue_body, maintainer_answer, resolution}."""
        doc_ids = list(dict.fromkeys(c.document_id for c in ranked))
        # fetch ALL chunks for matched docs (no exclusions — we want the full picture)
        all_by_doc = await fetch_sibling_chunks(conn, doc_ids, exclude_chunk_ids=set())

        # merge matched chunk back into the per-doc pool
        for chunk in ranked:
            from app.repositories.chunk_repository import ScoredChunk
            scored = ScoredChunk(
                id=chunk.id,
                document_id=chunk.document_id,
                chunk_type=chunk.chunk_type,
                content=chunk.content,
                metadata=chunk.metadata.model_dump(),
                score=chunk.fused_score,
            )
            pool = all_by_doc.setdefault(chunk.document_id, [])
            if not any(s.id == chunk.id for s in pool):
                pool.append(scored)

        seen: set[int] = set()
        documents: list[RetrievedDocument] = []
        for rank, chunk in enumerate(ranked, start=1):
            doc_id = chunk.document_id
            if doc_id in seen:
                continue
            seen.add(doc_id)

            all_chunks = {s.chunk_type: s.content for s in all_by_doc.get(doc_id, [])}
            source_type = chunk.metadata.source_type
            documents.append(
                RetrievedDocument(
                    document_id=doc_id,
                    source_url=chunk.metadata.source_url,
                    source_type=source_type,
                    canonical_label=chunk.metadata.canonical_label,
                    rank=rank,
                    rerank_score=chunk.rerank_score,
                    fused_score=chunk.fused_score,
                    issue_body=all_chunks.get("issue_body"),
                    maintainer_answer=all_chunks.get("maintainer_answer"),
                    resolution=all_chunks.get("resolution"),
                    doc_content=all_chunks.get("doc_section"),
                )
            )
        return documents

    async def aclose(self) -> None:
        await self._http.aclose()
