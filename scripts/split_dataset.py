from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


def parse_timestamp(value: str | None) -> datetime:
    if not value:
        return datetime.min
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("target_label"):
                rows.append(row)
    return sorted(rows, key=lambda item: parse_timestamp(item.get("closed_at")))


def chronological_split(
    rows: list[dict[str, Any]],
    test_ratio: float = 0.2,
    val_ratio: float = 0.1,
) -> dict[str, list[dict[str, Any]]]:
    by_label: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_label[row["target_label"]].append(row)

    splits: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "test": []}
    for label_rows in by_label.values():
        count = len(label_rows)
        test_count = max(1, int(count * test_ratio)) if count >= 3 else 0
        val_count = max(1, int(count * val_ratio)) if count >= 5 else 0
        train_end = max(0, count - test_count - val_count)
        val_end = count - test_count
        splits["train"].extend(label_rows[:train_end])
        splits["val"].extend(label_rows[train_end:val_end])
        splits["test"].extend(label_rows[val_end:])

    for split_rows in splits.values():
        split_rows.sort(key=lambda item: parse_timestamp(item.get("closed_at")))
    return splits


def validate_chronology(splits: dict[str, list[dict[str, Any]]]) -> None:
    labels = {
        str(row["target_label"])
        for split_rows in splits.values()
        for row in split_rows
        if row.get("target_label")
    }
    for label in labels:
        train_rows = [row for row in splits["train"] if row.get("target_label") == label]
        test_rows = [row for row in splits["test"] if row.get("target_label") == label]
        if not train_rows or not test_rows:
            continue
        latest_train = max(parse_timestamp(row.get("closed_at")) for row in train_rows)
        earliest_test = min(parse_timestamp(row.get("closed_at")) for row in test_rows)
        if latest_train > earliest_test:
            raise ValueError(
                f"chronological split violated for {label}: test must be newer than train"
            )


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = ["id", "repo", "number", "title", "body", "labels", "target_label", "closed_at"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    name: json.dumps(row[name]) if name == "labels" else row.get(name)
                    for name in fieldnames
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create chronological stratified issue splits.")
    parser.add_argument("--input", type=Path, default=Path("data/raw/pandas_issues.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    rows = load_rows(args.input)
    splits = chronological_split(rows)
    validate_chronology(splits)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, split_rows in splits.items():
        write_csv(args.output_dir / f"{name}.csv", split_rows)
    print(" ".join(f"{name}={len(split_rows)}" for name, split_rows in splits.items()))


if __name__ == "__main__":
    main()
