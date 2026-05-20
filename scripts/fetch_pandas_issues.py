from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from scripts.label_mapping import map_issue_labels

GITHUB_API = "https://api.github.com"
REPO = "pandas-dev/pandas"
CLASS_FETCH_LABELS: dict[str, tuple[str, ...]] = {
    "bug": ("Bug", "Regression"),
    "docs": ("Docs", "Documentation"),
    "feature": (
        "Enhancement",
        "Feature",
        "API Design",
        "Change Default Keyword/Option Request",
        "PDEP",
    ),
    "question": ("Usage Question", "Question"),
}
CLASS_TARGETS = ("bug", "docs", "feature", "question")


def build_request(url: str, token: str | None) -> urllib.request.Request:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "maintainers-copilot-dataset-fetcher",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.Request(url, headers=headers)  # noqa: S310


def fetch_json(url: str, token: str | None) -> tuple[Any, dict[str, str]]:
    request = build_request(url, token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return json.loads(response.read().decode("utf-8")), dict(response.headers)
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"GitHub request failed: {exc.code} {exc.reason}\n"
            f"URL: {url}\n"
            f"Response: {error_body[:1000]}"
        ) from exc


def normalize_issue(issue: dict[str, Any]) -> dict[str, Any]:
    labels = [label["name"] for label in issue.get("labels", []) if "name" in label]
    return {
        "id": issue["id"],
        "repo": REPO,
        "number": issue["number"],
        "title": issue.get("title") or "",
        "body": issue.get("body") or "",
        "labels": labels,
        "target_label": map_issue_labels(labels),
        "created_at": issue["created_at"],
        "closed_at": issue.get("closed_at"),
        "html_url": issue.get("html_url"),
        "comments_count": int(issue.get("comments") or 0),
        "author_association": issue.get("author_association"),
    }


def fetch_issue_page(
    token: str | None,
    page: int,
    source_label: str | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    query_params = {
        "state": "closed",
        "per_page": 100,
        "page": page,
        "sort": "updated",
        "direction": "desc",
    }
    if source_label is not None:
        query_params["labels"] = source_label
    query = urllib.parse.urlencode(query_params)
    url = f"{GITHUB_API}/repos/{REPO}/issues?{query}"
    batch, headers = fetch_json(url, token)
    issues = [normalize_issue(item) for item in batch if "pull_request" not in item]
    has_next = 'rel="next"' in headers.get("Link", "")
    return issues, has_next


def fetch_closed_issues(
    limit: int,
    token: str | None,
    max_pages: int = 30,
    source_label: str | None = None,
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    page = 1
    while len(issues) < limit and page <= max_pages:
        page_issues, has_next = fetch_issue_page(token=token, page=page, source_label=source_label)
        if not page_issues:
            break
        for issue in page_issues:
            issues.append(issue)
            if len(issues) >= limit:
                break
        if not has_next:
            break
        page += 1
        time.sleep(0.2)
    return issues[:limit]


def dedupe_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[int] = set()
    deduped: list[dict[str, Any]] = []
    for issue in issues:
        issue_id = int(issue["id"])
        if issue_id in seen:
            continue
        seen.add(issue_id)
        deduped.append(issue)
    return deduped


def mapped_class_counts(issues: list[dict[str, Any]]) -> dict[str, int]:
    return {
        target: sum(1 for issue in issues if issue["target_label"] == target)
        for target in CLASS_TARGETS
    }


def fetch_balanced_closed_issues(
    token: str | None,
    recent_limit: int,
    target_per_class: int,
    max_pages_per_source_label: int,
) -> list[dict[str, Any]]:
    issues = fetch_closed_issues(limit=recent_limit, token=token, max_pages=10)
    issues = dedupe_issues(issues)
    print(f"recent_stream kept={len(issues)} mapped_counts={mapped_class_counts(issues)}")

    for target, source_labels in CLASS_FETCH_LABELS.items():
        page_by_label = {source_label: 1 for source_label in source_labels}
        exhausted_labels: set[str] = set()
        while (
            mapped_class_counts(issues)[target] < target_per_class
            and len(exhausted_labels) < len(source_labels)
        ):
            for source_label in source_labels:
                if source_label in exhausted_labels:
                    continue
                page = page_by_label[source_label]
                if page > max_pages_per_source_label:
                    exhausted_labels.add(source_label)
                    continue

                page_issues, has_next = fetch_issue_page(
                    token=token,
                    page=page,
                    source_label=source_label,
                )
                before = len(issues)
                issues = dedupe_issues([*issues, *page_issues])
                counts = mapped_class_counts(issues)
                print(
                    f"label_fetch target={target} source_label={source_label!r} "
                    f"page={page} page_kept={len(page_issues)} new_unique={len(issues) - before} "
                    f"mapped_counts={counts}"
                )

                page_by_label[source_label] += 1
                if not has_next:
                    exhausted_labels.add(source_label)
                if counts[target] >= target_per_class:
                    break
                time.sleep(0.2)

        if mapped_class_counts(issues)[target] < target_per_class:
            print(
                f"warning: target={target} reached {mapped_class_counts(issues)[target]} "
                f"mapped examples, below requested {target_per_class}"
            )

    return dedupe_issues(issues)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch closed pandas issues for Week 7.")
    parser.add_argument("--recent-limit", type=int, default=500)
    parser.add_argument("--target-per-class", type=int, default=500)
    parser.add_argument("--max-pages-per-source-label", type=int, default=30)
    parser.add_argument("--output", type=Path, default=Path("data/raw/pandas_issues.jsonl"))
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    issues = fetch_balanced_closed_issues(
        token=token,
        recent_limit=args.recent_limit,
        target_per_class=args.target_per_class,
        max_pages_per_source_label=args.max_pages_per_source_label,
    )
    with args.output.open("w", encoding="utf-8") as handle:
        for issue in issues:
            handle.write(json.dumps(issue, ensure_ascii=True) + "\n")

    mapped = sum(1 for issue in issues if issue["target_label"] is not None)
    print(f"wrote={len(issues)} mapped={mapped} output={args.output}")


if __name__ == "__main__":
    main()
