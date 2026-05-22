from app.domain.tools import (
    ToolEntity,
    ToolNerRequest,
    ToolNerResponse,
    ToolSummaryRequest,
    ToolSummaryResponse,
)
from app.infra.config import Settings, get_settings
from app.infra.dependencies import get_model_server_client
from app.main import create_app
from app.services.model_server_client import ModelServerClientError
from fastapi.testclient import TestClient


class FakeModelServerClient:
    async def extract_entities(self, request: ToolNerRequest) -> ToolNerResponse:
        return ToolNerResponse(
            entities=[ToolEntity(text="pd.DataFrame", label="DOTTED_API", start=0, end=12)],
            model_name="fake-ner",
        )

    async def summarize(self, request: ToolSummaryRequest) -> ToolSummaryResponse:
        return ToolSummaryResponse(summary=f"summary:{request.max_sentences}", model_name="fake")


class FailingModelServerClient:
    async def extract_entities(self, request: ToolNerRequest) -> ToolNerResponse:
        raise ModelServerClientError("model-server is unavailable")

    async def summarize(self, request: ToolSummaryRequest) -> ToolSummaryResponse:
        raise ModelServerClientError("model-server is unavailable")


def test_tools_ner_route_forwards_to_model_server_client() -> None:
    app = create_app(Settings(strict_boot=False))
    app.dependency_overrides[get_model_server_client] = lambda: FakeModelServerClient()

    with TestClient(app) as client:
        response = client.post("/v1/tools/ner", json={"text": "pd.DataFrame fails"})

    assert response.status_code == 200
    assert response.json() == {
        "entities": [{"text": "pd.DataFrame", "label": "DOTTED_API", "start": 0, "end": 12}],
        "model_name": "fake-ner",
    }
    get_settings.override = None
    get_settings.cache_clear()


def test_tools_summarize_route_forwards_to_model_server_client() -> None:
    app = create_app(Settings(strict_boot=False))
    app.dependency_overrides[get_model_server_client] = lambda: FakeModelServerClient()

    with TestClient(app) as client:
        response = client.post(
            "/v1/tools/summarize",
            json={"text": "First sentence. Second sentence.", "max_sentences": 2},
        )

    assert response.status_code == 200
    assert response.json() == {"summary": "summary:2", "model_name": "fake"}
    get_settings.override = None
    get_settings.cache_clear()


def test_tools_routes_return_503_when_model_server_fails() -> None:
    app = create_app(Settings(strict_boot=False))
    app.dependency_overrides[get_model_server_client] = lambda: FailingModelServerClient()

    with TestClient(app) as client:
        response = client.post("/v1/tools/ner", json={"text": "pd.DataFrame fails"})

    assert response.status_code == 503
    assert response.json() == {"detail": "model-server is unavailable"}
    get_settings.override = None
    get_settings.cache_clear()
