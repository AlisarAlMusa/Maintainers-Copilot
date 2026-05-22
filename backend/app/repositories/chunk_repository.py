import json
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.domain.rag import ChunkMetadata, ChunkRecord, ChunkType, RetrievalFilters, RetrievedChunk


@dataclass
class ScoredChunk:
    id: int
    document_id: int
    chunk_type: str
    content: str
    metadata: dict
    score: float


def _build_filter_clause(filters: RetrievalFilters) -> tuple[str, dict]:
    """Build SQL WHERE fragment and params from RetrievalFilters.

    Filtering is applied inside the query (pre-search), not as post-processing,
    so it reduces the search space before vector similarity is computed.
    """
    conditions: list[str] = []
    params: dict = {}

    if filters.repo:
        conditions.append("metadata->>'repo' = :filter_repo")
        params["filter_repo"] = filters.repo

    if filters.source_type:
        conditions.append("metadata->>'source_type' = :filter_source_type")
        params["filter_source_type"] = filters.source_type

    if filters.chunk_type:
        conditions.append("chunk_type = :filter_chunk_type")
        params["filter_chunk_type"] = filters.chunk_type

    if filters.label:
        conditions.append("metadata->>'label' = :filter_label")
        params["filter_label"] = filters.label

    if filters.canonical_label:
        conditions.append("metadata->>'canonical_label' = :filter_canonical_label")
        params["filter_canonical_label"] = filters.canonical_label

    if filters.issue_canonical_label:
        # Keep docs unconditionally; only filter resolved_issue chunks by label.
        conditions.append(
            "(metadata->>'source_type' != 'resolved_issue' "
            "OR metadata->>'canonical_label' = :filter_issue_canonical_label)"
        )
        params["filter_issue_canonical_label"] = filters.issue_canonical_label

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    return where, params


async def insert_chunks(conn: AsyncConnection, chunks: list[ChunkRecord]) -> None:
    """Batch-insert chunk records. Skips duplicates by (document_id, chunk_type)."""
    for chunk in chunks:
        embedding_str = "[" + ",".join(str(v) for v in chunk.embedding) + "]"
        await conn.execute(
            text(
                """
                INSERT INTO chunks (document_id, chunk_type, content, embedding, metadata)
                VALUES (:document_id, :chunk_type, :content, CAST(:embedding AS vector), CAST(:metadata AS jsonb))
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "document_id": chunk.document_id,
                "chunk_type": chunk.chunk_type,
                "content": chunk.content,
                "embedding": embedding_str,
                "metadata": json.dumps(chunk.metadata),
            },
        )


async def dense_search(
    conn: AsyncConnection,
    embedding: list[float],
    top_k: int,
    filters: RetrievalFilters,
) -> list[ScoredChunk]:
    """Cosine similarity search via pgvector HNSW index with pre-search filtering."""
    where, params = _build_filter_clause(filters)
    embedding_str = "[" + ",".join(str(v) for v in embedding) + "]"
    params["embedding"] = embedding_str
    params["top_k"] = top_k

    result = await conn.execute(
        text(
            f"""
            SELECT id, document_id, chunk_type, content, metadata,
                   1 - (embedding <=> CAST(:embedding AS vector)) AS score
            FROM chunks
            {where}
            ORDER BY embedding <=> CAST(:embedding AS vector)
            LIMIT :top_k
            """
        ),
        params,
    )
    return [
        ScoredChunk(
            id=row[0],
            document_id=row[1],
            chunk_type=row[2],
            content=row[3],
            metadata=row[4] or {},
            score=float(row[5]),
        )
        for row in result.fetchall()
    ]


async def sparse_search(
    conn: AsyncConnection,
    query_text: str,
    top_k: int,
    filters: RetrievalFilters,
) -> list[ScoredChunk]:
    """BM25-style full-text search via PostgreSQL tsvector with pre-search filtering."""
    where_extra, params = _build_filter_clause(filters)
    params["query"] = query_text
    params["top_k"] = top_k

    tsquery_cond = "content_tsv @@ plainto_tsquery('english', :query)"
    if where_extra:
        where_clause = f"{where_extra} AND {tsquery_cond}"
    else:
        where_clause = f"WHERE {tsquery_cond}"

    result = await conn.execute(
        text(
            f"""
            SELECT id, document_id, chunk_type, content, metadata,
                   ts_rank_cd(content_tsv, plainto_tsquery('english', :query)) AS score
            FROM chunks
            {where_clause}
            ORDER BY score DESC
            LIMIT :top_k
            """
        ),
        params,
    )
    return [
        ScoredChunk(
            id=row[0],
            document_id=row[1],
            chunk_type=row[2],
            content=row[3],
            metadata=row[4] or {},
            score=float(row[5]),
        )
        for row in result.fetchall()
    ]


def _to_retrieved_chunk(chunk: ScoredChunk, dense_score: float, sparse_score: float, fused: float) -> RetrievedChunk:
    raw_meta = chunk.metadata
    return RetrievedChunk(
        id=chunk.id,
        document_id=chunk.document_id,
        chunk_type=chunk.chunk_type,  # type: ignore[arg-type]
        content=chunk.content,
        metadata=ChunkMetadata(
            repo=raw_meta.get("repo", ""),
            source_type=raw_meta.get("source_type", "resolved_issue"),  # type: ignore[arg-type]
            source_url=raw_meta.get("source_url", ""),
            chunk_type=chunk.chunk_type,  # type: ignore[arg-type]
            issue_number=raw_meta.get("issue_number"),
            label=raw_meta.get("label"),
            canonical_label=raw_meta.get("canonical_label"),
            author_association=raw_meta.get("author_association"),
            section_title=raw_meta.get("section_title"),
        ),
        dense_score=dense_score,
        sparse_score=sparse_score,
        fused_score=fused,
    )


async def fetch_sibling_chunks(
    conn: AsyncConnection,
    document_ids: list[int],
    exclude_chunk_ids: set[int],
) -> dict[int, list[ScoredChunk]]:
    """Return all chunks for the given document_ids, excluding already-matched chunk ids."""
    if not document_ids:
        return {}
    id_list = ",".join(str(i) for i in document_ids)
    result = await conn.execute(
        text(
            f"""
            SELECT id, document_id, chunk_type, content, metadata
            FROM chunks
            WHERE document_id IN ({id_list})
            ORDER BY document_id,
                CASE chunk_type
                    WHEN 'issue_body' THEN 1
                    WHEN 'maintainer_answer' THEN 2
                    WHEN 'resolution' THEN 3
                    ELSE 4
                END
            """
        )
    )
    siblings: dict[int, list[ScoredChunk]] = {}
    for row in result.fetchall():
        chunk_id, doc_id = row[0], row[1]
        if chunk_id in exclude_chunk_ids:
            continue
        siblings.setdefault(doc_id, []).append(
            ScoredChunk(
                id=chunk_id,
                document_id=doc_id,
                chunk_type=row[2],
                content=row[3],
                metadata=row[4] or {},
                score=0.0,
            )
        )
    return siblings


def assemble_retrieved_chunks(
    dense_results: list[ScoredChunk],
    sparse_results: list[ScoredChunk],
    alpha: float,
) -> list[RetrievedChunk]:
    """Weighted linear fusion: final = alpha*norm(dense) + (1-alpha)*norm(sparse).

    Scores are min-max normalised per list before blending so the two scales
    are comparable regardless of the raw magnitude difference between cosine
    similarity and ts_rank_cd.
    """

    def _normalise(scores: list[float]) -> list[float]:
        if not scores:
            return scores
        lo, hi = min(scores), max(scores)
        span = hi - lo
        if span == 0:
            return [1.0] * len(scores)
        return [(s - lo) / span for s in scores]

    dense_norm = _normalise([c.score for c in dense_results])
    sparse_norm = _normalise([c.score for c in sparse_results])

    fused: dict[int, tuple[ScoredChunk, float, float, float]] = {}

    for chunk, norm_score in zip(dense_results, dense_norm, strict=True):
        fused[chunk.id] = (chunk, norm_score, 0.0, alpha * norm_score)

    for chunk, norm_score in zip(sparse_results, sparse_norm, strict=True):
        if chunk.id in fused:
            existing = fused[chunk.id]
            combined = existing[3] + (1 - alpha) * norm_score
            fused[chunk.id] = (existing[0], existing[1], norm_score, combined)
        else:
            fused[chunk.id] = (chunk, 0.0, norm_score, (1 - alpha) * norm_score)

    sorted_chunks = sorted(fused.values(), key=lambda x: x[3], reverse=True)
    return [_to_retrieved_chunk(c, d, s, f) for c, d, s, f in sorted_chunks]
