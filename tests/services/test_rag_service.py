"""Tests for RAG service: fusion logic, filter SQL contract, reranker fallback."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.repositories.chunk_repository import ScoredChunk, assemble_retrieved_chunks


# ---------------------------------------------------------------------------
# Weighted fusion tests (no I/O needed)
# ---------------------------------------------------------------------------

def _chunk(id_: int, score: float) -> ScoredChunk:
    return ScoredChunk(id=id_, document_id=1, chunk_type="issue_body", content="x", metadata={}, score=score)


def test_assemble_dense_only_alpha_1() -> None:
    dense = [_chunk(1, 0.9), _chunk(2, 0.7), _chunk(3, 0.5)]
    result = assemble_retrieved_chunks(dense, [], alpha=1.0)
    ids = [c.id for c in result]
    assert ids == [1, 2, 3]


def test_assemble_sparse_only_alpha_0() -> None:
    sparse = [_chunk(10, 0.8), _chunk(11, 0.4)]
    result = assemble_retrieved_chunks([], sparse, alpha=0.0)
    ids = [c.id for c in result]
    assert ids == [10, 11]


def test_assemble_hybrid_promotes_overlap() -> None:
    """A chunk in both lists should outscore a chunk in only one list."""
    dense = [_chunk(1, 0.9), _chunk(2, 0.5)]
    sparse = [_chunk(1, 0.8), _chunk(3, 0.6)]
    result = assemble_retrieved_chunks(dense, sparse, alpha=0.5)
    # chunk 1 appears in both lists → should rank first
    assert result[0].id == 1


def test_assemble_empty_inputs() -> None:
    assert assemble_retrieved_chunks([], [], alpha=0.5) == []


def test_assemble_scores_normalised() -> None:
    """fused_score for a chunk in only the dense list should be <= alpha."""
    dense = [_chunk(99, 0.8)]
    result = assemble_retrieved_chunks(dense, [], alpha=0.7)
    # Only chunk 99; normalised to 1.0; fused = 0.7 * 1.0 = 0.7
    assert result[0].fused_score == pytest.approx(0.7)


# ---------------------------------------------------------------------------
# Filter SQL contract: _build_filter_clause
# ---------------------------------------------------------------------------

def test_build_filter_clause_empty() -> None:
    from app.domain.rag import RetrievalFilters
    from app.repositories.chunk_repository import _build_filter_clause

    where, params = _build_filter_clause(RetrievalFilters())
    assert where == ""
    assert params == {}


def test_build_filter_clause_all_fields() -> None:
    from app.domain.rag import RetrievalFilters
    from app.repositories.chunk_repository import _build_filter_clause

    filters = RetrievalFilters(repo="pandas-dev/pandas", source_type="resolved_issue", chunk_type="maintainer_answer", label="bug")
    where, params = _build_filter_clause(filters)
    assert where.startswith("WHERE")
    assert "filter_repo" in params
    assert "filter_source_type" in params
    assert "filter_chunk_type" in params
    assert "filter_label" in params
    assert params["filter_repo"] == "pandas-dev/pandas"
    assert params["filter_chunk_type"] == "maintainer_answer"


def test_build_filter_clause_partial() -> None:
    from app.domain.rag import RetrievalFilters
    from app.repositories.chunk_repository import _build_filter_clause

    filters = RetrievalFilters(repo="pandas-dev/pandas")
    where, params = _build_filter_clause(filters)
    assert "filter_repo" in params
    assert "filter_source_type" not in params


# ---------------------------------------------------------------------------
# Reranker fallback (model-server unreachable)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rag_service_rerank_fallback_on_error() -> None:
    """If model-server /rerank is unreachable, service returns chunks in fused order."""
    from app.domain.rag import ChunkMetadata, RetrievedChunk
    from app.infra.config import Settings

    settings = Settings(
        azure_openai_endpoint=None,
        model_server_url="http://localhost:9999",  # unreachable
    )
    mock_embedding_client = MagicMock()
    mock_embedding_client.embed_query = AsyncMock(return_value=[0.1] * 1536)

    from app.services.rag_service import RagService

    service = RagService(settings=settings, embedding_client=mock_embedding_client)

    chunks = [
        RetrievedChunk(
            id=i,
            document_id=1,
            chunk_type="issue_body",
            content=f"chunk {i}",
            metadata=ChunkMetadata(),
            fused_score=float(3 - i),
        )
        for i in range(3)
    ]

    # Patch _rerank to simulate httpx error → fallback
    with patch.object(service, "_rerank", side_effect=service._rerank):
        result = await service._rerank("test query", chunks)

    # Fallback preserves fused_score order
    assert result[0].id == 0
    await service.aclose()
