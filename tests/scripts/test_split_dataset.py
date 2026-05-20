from scripts.split_dataset import chronological_split, parse_timestamp, validate_chronology


def make_row(index: int, label: str) -> dict[str, object]:
    return {
        "id": index,
        "repo": "pandas-dev/pandas",
        "number": index,
        "title": f"Issue {index}",
        "body": "",
        "labels": [label],
        "target_label": label,
        "closed_at": f"2026-01-{index:02d}T00:00:00Z",
    }


def test_chronological_split_keeps_test_newer_than_train_per_class() -> None:
    rows = [make_row(index, "bug" if index % 2 else "docs") for index in range(1, 21)]

    splits = chronological_split(rows, test_ratio=0.2, val_ratio=0.1)

    validate_chronology(splits)
    for label in {"bug", "docs"}:
        latest_train = max(
            parse_timestamp(str(row["closed_at"]))
            for row in splits["train"]
            if row["target_label"] == label
        )
        earliest_test = min(
            parse_timestamp(str(row["closed_at"]))
            for row in splits["test"]
            if row["target_label"] == label
        )
        assert latest_train <= earliest_test


def test_chronological_split_preserves_class_ratios() -> None:
    rows = [
        {
            **make_row(index, label),
            "closed_at": f"2026-01-{((index - 1) % 28) + 1:02d}T00:00:00Z",
        }
        for index, label in enumerate(["bug"] * 50 + ["docs"] * 50, 1)
    ]

    splits = chronological_split(rows, test_ratio=0.2, val_ratio=0.1)

    assert sum(1 for row in splits["test"] if row["target_label"] == "bug") == 10
    assert sum(1 for row in splits["test"] if row["target_label"] == "docs") == 10


def test_chronological_split_keeps_supported_classes_represented() -> None:
    rows = [make_row(index, "bug" if index % 2 else "docs") for index in range(1, 21)]

    splits = chronological_split(rows, test_ratio=0.2, val_ratio=0.1)

    assert {row["target_label"] for row in splits["train"]} == {"bug", "docs"}
    assert {row["target_label"] for row in splits["test"]} == {"bug", "docs"}
