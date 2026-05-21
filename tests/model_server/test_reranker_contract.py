"""Contract tests for model-server /rerank endpoint schema."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.domain.rerank import RankedResult, RerankResponse
from app.main import create_app


@pytest.fixture
def model_server_client():
    mock_reranker = MagicMock()
    mock_response = RerankResponse(
        results=[
            RankedResult(id=1, score=3.5),
            RankedResult(id=2, score=1.2),
        ],
        model_name="cross-encoder/ms-marco-MiniLM-L-6-v2",
    )
    mock_reranker.rerank = MagicMock(return_value=mock_response)

    from app.infra.dependencies import build_reranker_service

    with patch("app.infra.dependencies.build_reranker_service", return_value=mock_reranker):
        app = create_app()
        with TestClient(app) as c:
            yield c


def test_rerank_endpoint_exists(model_server_client) -> None:
    resp = model_server_client.post(
        "/rerank",
        json={
            "query": "How to fix groupby NaN?",
            "candidates": [
                {"id": 1, "content": "Use dropna=False in groupby."},
                {"id": 2, "content": "Unrelated content about merging."},
            ],
        },
    )
    assert resp.status_code == 200


def test_rerank_response_schema(model_server_client) -> None:
    resp = model_server_client.post(
        "/rerank",
        json={
            "query": "groupby NaN",
            "candidates": [{"id": 1, "content": "content A"}, {"id": 2, "content": "content B"}],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "results" in body
    assert "model_name" in body
    for result in body["results"]:
        assert "id" in result
        assert "score" in result


def test_rerank_empty_candidates_rejected(model_server_client) -> None:
    resp = model_server_client.post(
        "/rerank",
        json={"query": "groupby NaN", "candidates": []},
    )
    assert resp.status_code == 422


def test_rerank_empty_query_rejected(model_server_client) -> None:
    resp = model_server_client.post(
        "/rerank",
        json={"query": "", "candidates": [{"id": 1, "content": "something"}]},
    )
    assert resp.status_code == 422
