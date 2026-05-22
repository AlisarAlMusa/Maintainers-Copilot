import asyncio
from typing import Any

import httpx

from app.infra.config import Settings


class EmbeddingError(Exception):
    """Raised when the embedding API call fails."""


class AsyncEmbeddingClient:
    """Wraps Azure OpenAI embeddings endpoint. Loaded once in lifespan."""

    def __init__(self, settings: Settings) -> None:
        if not settings.azure_openai_endpoint or not settings.azure_openai_api_version:
            raise EmbeddingError("Azure OpenAI endpoint and api_version are required")
        base = settings.azure_openai_endpoint.rstrip("/")
        deployment = settings.azure_openai_embedding_deployment or "text-embedding-3-small"
        url = (
            f"{base}/openai/deployments/{deployment}/embeddings"
            f"?api-version={settings.azure_openai_api_version}"
        )
        self._url = url
        self._dimensions = settings.embedding_dimensions
        self._client = httpx.AsyncClient(
            headers={"api-key": settings.azure_openai_api_key or ""},
            timeout=30.0,
        )

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        results = await self._embed_texts([text])
        return results[0]

    async def embed_batch(self, texts: list[str], batch_size: int = 50) -> list[list[float]]:
        """Embed a list of texts in batches. Returns embeddings in the same order."""
        all_embeddings: list[list[float]] = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_results = await self._embed_texts(batch)
            all_embeddings.extend(batch_results)
        return all_embeddings

    async def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        payload: dict[str, Any] = {"input": texts, "dimensions": self._dimensions}
        try:
            response = await self._client.post(self._url, json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Embedding request failed: {exc}") from exc
        data = response.json()
        # Sort by index to guarantee order matches input
        items = sorted(data["data"], key=lambda x: x["index"])
        return [item["embedding"] for item in items]

    async def aclose(self) -> None:
        await self._client.aclose()


def embed_texts_sync(client: AsyncEmbeddingClient, texts: list[str]) -> list[list[float]]:
    """Synchronous wrapper for use in asyncio.to_thread contexts."""
    return asyncio.get_event_loop().run_until_complete(client.embed_batch(texts))
