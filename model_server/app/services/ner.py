import asyncio
import re
from dataclasses import dataclass

from app.domain.inference import Entity, NerRequest, NerResponse


@dataclass(frozen=True)
class EntityCandidate:
    text: str
    label: str
    start: int
    end: int
    priority: int


class NerService:
    async def extract_entities(self, request: NerRequest) -> NerResponse:
        entities = await asyncio.to_thread(extract_code_entities, request.text)
        return NerResponse(entities=entities, model_name="deterministic-code-ner-v1")


def extract_code_entities(text: str) -> list[Entity]:
    patterns: tuple[tuple[str, str, int], ...] = (
        ("CODE_SPAN", r"`([^`\n]+)`", 0),
        (
            "FILE_PATH",
            r"\b(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.(?:py|pyx|pyi|md|rst|txt|csv|json|toml|yaml|yml)\b",
            1,
        ),
        ("EXCEPTION", r"\b[A-Z][A-Za-z0-9_]*(?:Error|Exception|Warning)\b", 2),
        (
            "VERSION",
            r"\b(?:Python|pandas|NumPy|numpy|pyarrow|pytest)\s+v?\d+(?:\.\d+){1,3}\b",
            3,
        ),
        ("PYTHON_CALL", r"\b[A-Za-z_][A-Za-z0-9_]*\(\)", 4),
        (
            "DOTTED_API",
            r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b",
            5,
        ),
    )
    candidates: list[EntityCandidate] = []
    for label, pattern, priority in patterns:
        for match in re.finditer(pattern, text):
            group_index = 1 if label == "CODE_SPAN" else 0
            entity_text = match.group(group_index).strip()
            if not entity_text:
                continue
            candidates.append(
                EntityCandidate(
                    text=entity_text,
                    label=label,
                    start=match.start(group_index),
                    end=match.end(group_index),
                    priority=priority,
                )
            )

    selected: list[EntityCandidate] = []
    for candidate in sorted(
        candidates,
        key=lambda item: (item.priority, -(item.end - item.start), item.start, item.end),
    ):
        overlaps = any(
            candidate.start < existing.end and existing.start < candidate.end
            for existing in selected
        )
        if not overlaps:
            selected.append(candidate)

    return [
        Entity(text=item.text, label=item.label, start=item.start, end=item.end)
        for item in sorted(selected, key=lambda entity: (entity.start, entity.end))
    ]
