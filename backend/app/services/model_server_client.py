import httpx

from app.domain.tools import (
    ToolClassifyRequest,
    ToolClassifyResponse,
    ToolNerRequest,
    ToolNerResponse,
    ToolSummaryRequest,
    ToolSummaryResponse,
)
from app.infra.config import Settings


class ModelServerClientError(RuntimeError):
    """Raised when the model-server cannot satisfy a tool request."""


class ModelServerClient:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.model_server_url.rstrip("/")
        self._timeout = settings.http_timeout_seconds

    async def classify(self, request: ToolClassifyRequest) -> ToolClassifyResponse:
        payload = request.model_dump()
        data = await self._post_json(path="/classify", payload=payload)
        return ToolClassifyResponse.model_validate(data)

    async def extract_entities(self, request: ToolNerRequest) -> ToolNerResponse:
        payload = request.model_dump()
        data = await self._post_json(path="/ner", payload=payload)
        return ToolNerResponse.model_validate(data)

    async def summarize(self, request: ToolSummaryRequest) -> ToolSummaryResponse:
        payload = request.model_dump()
        data = await self._post_json(path="/summarize", payload=payload)
        return ToolSummaryResponse.model_validate(data)

    async def _post_json(self, path: str, payload: dict[str, object]) -> dict[str, object]:
        try:
            async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
                response = await client.post(path, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise ModelServerClientError("model-server request timed out") from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            raise ModelServerClientError(
                f"model-server returned HTTP {status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelServerClientError("model-server is unavailable") from exc

        if not isinstance(data, dict):
            raise ModelServerClientError("model-server returned a non-object JSON response")
        return data
