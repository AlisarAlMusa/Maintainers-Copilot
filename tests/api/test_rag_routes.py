"""Contract tests for RAG API routes: POST /v1/rag/query and POST /v1/rag/ingest."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.domain.rag import ChunkMetadata, RagPipeline, RagQueryResponse, RetrievedChunk
from app.infra.config import Settings
from app.main import create_app


def _make_settings(**overrides) -> Settings:
    defaults = {
        "strict_boot": False,
        "azure_openai_endpoint": None,
        "azure_openai_api_key": None,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _mock_response(pipeline: RagPipeline = RagPipeline.HYBRID_REWRITE_RERANK) -> RagQueryResponse:
    return RagQueryResponse(
        chunks=[
            RetrievedChunk(
                id=1,
                document_id=1,
                chunk_type="maintainer_answer",
                content="Use dropna=False in groupby.",
                metadata=ChunkMetadata(repo="pandas-dev/pandas"),
                dense_score=0.9,
                fused_score=0.85,
            )
        ],
        original_query="groupby NaN",
        pipeline=pipeline,
    )


@pytest.fixture
def client_with_mocked_rag():
    """TestClient with RAG service and DB connection mocked out via dependency_overrides."""
    mock_rag = MagicMock()
    mock_rag.retrieve = AsyncMock(return_value=_mock_response())

    mock_conn = AsyncMock()

    async def _fake_get_db_conn():
        yield mock_conn

    async def _fake_get_rag_service():
        return mock_rag

    from app.infra.dependencies import get_db_conn, get_rag_service

    settings = _make_settings()
    app = create_app(settings=settings)
    app.dependency_overrides[get_db_conn] = _fake_get_db_conn
    app.dependency_overrides[get_rag_service] = _fake_get_rag_service
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


def test_rag_query_returns_200(client_with_mocked_rag) -> None:
    resp = client_with_mocked_rag.post(
        "/v1/rag/query",
        json={"query": "groupby NaN", "top_k": 5},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "chunks" in body
    assert body["pipeline"] == RagPipeline.HYBRID_REWRITE_RERANK.value
    assert len(body["chunks"]) == 1
    assert body["chunks"][0]["chunk_type"] == "maintainer_answer"


def test_rag_query_response_schema(client_with_mocked_rag) -> None:
    resp = client_with_mocked_rag.post(
        "/v1/rag/query",
        json={"query": "merge duplicates"},
    )
    assert resp.status_code == 200
    body = resp.json()
    chunk = body["chunks"][0]
    assert "id" in chunk
    assert "content" in chunk
    assert "metadata" in chunk
    assert "fused_score" in chunk
    assert "latency_ms" in body


def test_rag_ingest_returns_202(client_with_mocked_rag) -> None:
    resp = client_with_mocked_rag.post("/v1/rag/ingest")
    assert resp.status_code == 202
    assert resp.json()["status"] == "accepted"


def test_rag_query_empty_string_rejected(client_with_mocked_rag) -> None:
    resp = client_with_mocked_rag.post(
        "/v1/rag/query",
        json={"query": ""},
    )
    assert resp.status_code == 422


@pytest.mark.parametrize("pipeline", [p.value for p in RagPipeline])
def test_rag_query_all_pipeline_variants_accepted(client_with_mocked_rag, pipeline: str) -> None:
    resp = client_with_mocked_rag.post(
        "/v1/rag/query",
        json={"query": "groupby NaN", "pipeline": pipeline},
    )
    assert resp.status_code == 200


def test_rag_query_invalid_pipeline_rejected(client_with_mocked_rag) -> None:
    resp = client_with_mocked_rag.post(
        "/v1/rag/query",
        json={"query": "groupby NaN", "pipeline": "nonexistent_mode"},
    )
    assert resp.status_code == 422
