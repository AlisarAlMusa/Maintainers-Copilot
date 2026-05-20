from __future__ import annotations

LABEL_MAPPING: dict[str, str] = {
    "usage question": "question",
    "question": "question",
    "docs": "docs",
    "documentation": "docs",
    "bug": "bug",
    "regression": "bug",
    "enhancement": "feature",
    "feature": "feature",
    "api design": "feature",
    "change default keyword/option request": "feature",
    "pdep": "feature",
}

LABEL_PRECEDENCE: tuple[str, ...] = ("question", "docs", "bug", "feature")


def normalize_label(label: str) -> str:
    return " ".join(label.strip().lower().replace(":", " ").split())


def map_issue_labels(labels: list[str] | str | None) -> str | None:
    if labels is None:
        return None

    label_values = [labels] if isinstance(labels, str) else labels
    mapped_targets: set[str] = set()
    for raw_label in label_values:
        normalized = normalize_label(raw_label)
        if normalized in LABEL_MAPPING:
            mapped_targets.add(LABEL_MAPPING[normalized])
    for target in LABEL_PRECEDENCE:
        if target in mapped_targets:
            return target
    return None
