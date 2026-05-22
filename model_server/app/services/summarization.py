import asyncio
import re

import structlog

from app.domain.inference import SummaryRequest, SummaryResponse
from app.infra.config import Settings

log = structlog.get_logger(__name__)


class SummarizationService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def summarize(self, request: SummaryRequest) -> SummaryResponse:
        summary, model_name = await self._summarize_with_fallback(
            request.text,
            request.max_sentences,
        )
        return SummaryResponse(summary=summary, model_name=model_name)

    async def _summarize_with_fallback(self, text: str, max_sentences: int) -> tuple[str, str]:
        if not self._azure_configured:
            log.warning(
                "summarizer.azure_not_configured",
                endpoint=bool(self._settings.azure_openai_endpoint),
                api_key=bool(self._settings.azure_openai_api_key),
                api_version=bool(self._settings.azure_openai_api_version),
                chat_deployment=bool(self._settings.azure_openai_chat_deployment),
            )
            summary = await asyncio.to_thread(summarize_text, text, max_sentences)
            return summary, "extractive-summary-fallback"

        try:
            return await self._summarize_with_azure(text=text, max_sentences=max_sentences)
        except Exception as exc:
            log.warning("summarizer.azure_failed", error=str(exc))
            summary = await asyncio.to_thread(summarize_text, text, max_sentences)
            return summary, "extractive-summary-fallback"

    @property
    def _azure_configured(self) -> bool:
        return all(
            (
                self._settings.azure_openai_endpoint,
                self._settings.azure_openai_api_key,
                self._settings.azure_openai_api_version,
                self._settings.azure_openai_chat_deployment,
            )
        )

    async def _summarize_with_azure(self, text: str, max_sentences: int) -> tuple[str, str]:
        from openai import AsyncAzureOpenAI

        client = AsyncAzureOpenAI(
            azure_endpoint=self._settings.azure_openai_endpoint or "",
            api_key=self._settings.azure_openai_api_key or "",
            api_version=self._settings.azure_openai_api_version or "",
            timeout=self._settings.http_timeout_seconds,
        )
        prompt = (
            "Summarize this GitHub issue or maintainer thread for a software maintainer. "
            f"Use at most {max_sentences} concise sentences. Include the reported symptom, "
            "important technical details, and likely maintainer action when present. "
            "Do not invent facts.\n\n"
            f"{text[:12000]}"
        )
        attempts = max(1, self._settings.http_retry_attempts)
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                response = await client.chat.completions.create(
                    model=self._settings.azure_openai_chat_deployment or "",
                    messages=[
                        {
                            "role": "system",
                            "content": "You write grounded, concise summaries for maintainers.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0,
                    max_tokens=220,
                )
                content = response.choices[0].message.content or ""
                summary = content.strip()
                if summary:
                    return summary, "azure-openai-summary"
            except Exception as exc:
                last_error = exc
                if attempt < attempts - 1:
                    await asyncio.sleep(min(2**attempt, 4))
        if last_error is not None:
            raise last_error
        raise RuntimeError("Azure summarizer returned an empty summary")


def summarize_text(text: str, max_sentences: int) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(sentence for sentence in sentences[:max_sentences] if sentence)
