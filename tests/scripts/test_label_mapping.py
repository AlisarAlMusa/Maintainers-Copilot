from scripts.label_mapping import map_issue_labels, normalize_label


def test_normalize_label_is_deterministic() -> None:
    assert normalize_label("  API: Design  ") == "api design"


def test_map_issue_labels_maps_supported_labels() -> None:
    assert map_issue_labels(["Needs discussion", "Docs"]) == "docs"
    assert map_issue_labels(["Enhancement"]) == "feature"
    assert map_issue_labels(["Bug"]) == "bug"
    assert map_issue_labels(["Usage Question"]) == "question"


def test_map_issue_labels_uses_project_precedence() -> None:
    assert map_issue_labels(["Bug", "Usage Question"]) == "question"
    assert map_issue_labels(["Enhancement", "Docs"]) == "docs"
    assert map_issue_labels(["API Design", "Regression"]) == "bug"


def test_map_issue_labels_ignores_unknown_labels() -> None:
    assert map_issue_labels(["Needs Triage", "Good First Issue"]) is None
    assert map_issue_labels(None) is None
