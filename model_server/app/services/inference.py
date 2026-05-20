import asyncio
import re

from app.domain.inference import (
    ClassificationRequest,
    ClassificationResponse,
    Entity,
    NerRequest,
    NerResponse,
    SummaryRequest,
    SummaryResponse,
)
from app.infra.config import Settings


class InferenceService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def classify(self, request: ClassificationRequest) -> ClassificationResponse:
        label = await asyncio.to_thread(self._rule_based_label, f"{request.title}\n{request.body}")
        return ClassificationResponse(label=label, confidence=0.25, model_name="stub-rule-baseline")

    async def extract_entities(self, request: NerRequest) -> NerResponse:
        entities = await asyncio.to_thread(self._extract_code_entities, request.text)
        return NerResponse(entities=entities, model_name="stub-regex-ner")

    async def summarize(self, request: SummaryRequest) -> SummaryResponse:
        summary = await asyncio.to_thread(self._summarize_text, request.text, request.max_sentences)
        return SummaryResponse(summary=summary, model_name="stub-extractive-summary")

    @staticmethod
    def _rule_based_label(text: str) -> str:
        lowered = text.lower()
        if any(term in lowered for term in ("doc", "documentation", "readme")):
            return "docs"
        if any(term in lowered for term in ("feature", "enhancement", "support")):
            return "feature"
        if any(term in lowered for term in ("how do i", "question", "usage")):
            return "question"
        return "bug"

    @staticmethod
    def _extract_code_entities(text: str) -> list[Entity]:
        pattern = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*|[A-Za-z_][A-Za-z0-9_]*\(\))")
        entities: list[Entity] = []
        for match in pattern.finditer(text):
            entities.append(
                Entity(text=match.group(0), label="CODE_SYMBOL", start=match.start(), end=match.end())
            )
        return entities

    @staticmethod
    def _summarize_text(text: str, max_sentences: int) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        return " ".join(sentence for sentence in sentences[:max_sentences] if sentence)
