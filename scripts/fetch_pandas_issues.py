"""Fetch resolved pandas GitHub issues with maintainer answers for the RAG corpus.

Fetches label-balanced issues across the four canonical classes defined in
DECISIONS.md:
  bug      ← Bug, Regression
  feature  ← Enhancement, Feature, API Design, PDEP
  docs     ← Docs, Documentation
  question ← Usage Question, Question

For each class, fetches until TARGET_PER_CLASS issues with maintainer answers
are collected, then moves to the next class.

Output: data/raw/rag_issues.jsonl

Run:
    python -m scripts.fetch_pandas_issues [--target-per-class 150]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import structlog
from dotenv import load_dotenv  # type: ignore[import-untyped]

REPO = "pandas-dev/pandas"
GITHUB_API = "https://api.github.com"
MAINTAINER_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}

# Canonical class → raw GitHub labels to fetch (DECISIONS.md mapping)
CLASS_LABELS: dict[str, list[str]] = {
    "bug":      ["Bug", "Regression"],
    "feature":  ["Enhancement", "Feature", "API Design", "PDEP"],
    "docs":     ["Docs", "Documentation"],
    "question": ["Usage Question", "Question"],
}


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="%H:%M:%S"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


log = structlog.get_logger(__name__)


async def _fetch_github_token(vault_addr: str, vault_token: str) -> str:
    try:
        async with httpx.AsyncClient(
            base_url=vault_addr,
            headers={"X-Vault-Token": vault_token},
            timeout=10.0,
        ) as client:
            resp = await client.get("/v1/secret/data/maintainers-copilot/github")
            if resp.status_code == 404:
                return ""
            resp.raise_for_status()
            token = str(resp.json()["data"]["data"].get("github_token", ""))
            if token:
                log.info("vault.secret.loaded", path="maintainers-copilot/github")
            return token
    except httpx.HTTPError as exc:
        log.warning("vault.unreachable", error=str(exc))
        return ""


def _github_headers(token: str) -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def _fetch_issues_by_label(
    client: httpx.AsyncClient,
    token: str,
    label: str,
    page: int,
) -> list[dict[str, Any]]:
    resp = await client.get(
        f"{GITHUB_API}/repos/{REPO}/issues",
        params={"state": "closed", "labels": label, "per_page": 100, "page": page,
                "sort": "updated", "direction": "desc"},
        headers=_github_headers(token),
    )
    if resp.status_code == 403:
        log.warning("github.rate_limited", label=label, page=page)
        return []
    resp.raise_for_status()
    return [item for item in resp.json() if "pull_request" not in item]


async def _fetch_maintainer_answer_and_resolution(
    client: httpx.AsyncClient,
    token: str,
    issue: dict[str, Any],
) -> tuple[str | None, str | None]:
    try:
        resp = await client.get(issue["comments_url"], headers=_github_headers(token))
        resp.raise_for_status()
    except httpx.HTTPError:
        return None, None

    comments = [c for c in resp.json() if c.get("body", "").strip()]
    if not comments:
        return None, None

    maintainer_answer = next(
        (c["body"].strip() for c in comments if c.get("author_association") in MAINTAINER_ASSOCIATIONS),
        None,
    )
    if not maintainer_answer:
        return None, None

    last_body = comments[-1]["body"].strip()
    resolution = last_body if last_body != maintainer_answer else None
    return maintainer_answer, resolution


async def fetch_class(
    client: httpx.AsyncClient,
    github_token: str,
    canonical: str,
    raw_labels: list[str],
    target: int,
    exclude_numbers: set[int],
) -> list[dict[str, Any]]:
    """Fetch up to `target` issues for one canonical class across all its raw labels."""
    results: list[dict[str, Any]] = []
    seen_numbers: set[int] = set()

    for raw_label in raw_labels:
        if len(results) >= target:
            break
        page = 1
        stall = 0
        while len(results) < target:
            issues = await _fetch_issues_by_label(client, github_token, raw_label, page)
            if not issues:
                break

            gained = 0
            for issue in issues:
                number = issue["number"]
                if number in exclude_numbers or number in seen_numbers:
                    continue
                body = (issue.get("body") or "").strip()
                if not body:
                    continue

                answer, resolution = await _fetch_maintainer_answer_and_resolution(
                    client, github_token, issue
                )
                if not answer:
                    continue

                seen_numbers.add(number)
                results.append({
                    "number": number,
                    "title": (issue.get("title") or "").strip(),
                    "body": body,
                    "html_url": issue.get("html_url", ""),
                    "labels": [lbl["name"] for lbl in issue.get("labels", [])],
                    "canonical_label": canonical,
                    "created_at": issue.get("created_at"),
                    "closed_at": issue.get("closed_at"),
                    "maintainer_answer": answer,
                    "resolution": resolution,
                })
                gained += 1
                if len(results) >= target:
                    break
                await asyncio.sleep(0.05)

            log.info(
                "fetch.label_page",
                canonical=canonical, label=raw_label, page=page,
                collected=len(results), target=target,
            )

            stall = 0 if gained > 0 else stall + 1
            if stall >= 3 or not issues:
                break
            page += 1
            await asyncio.sleep(0.3)

    log.info("fetch.class_done", canonical=canonical, collected=len(results), target=target)
    return results


async def main() -> None:
    load_dotenv()
    _configure_logging()

    parser = argparse.ArgumentParser()
    parser.add_argument("--target-per-class", type=int, default=150)
    parser.add_argument("--output", type=Path, default=Path("data/raw/rag_issues.jsonl"))
    args = parser.parse_args()

    vault_addr = os.environ.get("LOCAL_VAULT_ADDR", "http://localhost:8200")
    vault_token = os.environ.get("VAULT_TOKEN", "dev-root-token")
    github_token = await _fetch_github_token(vault_addr, vault_token)
    if not github_token:
        log.warning("fetch.no_token", hint="Set VAULT_SECRET_GITHUB_TOKEN in .env")

    # Exclude classifier training issues so the RAG corpus has no overlap with them.
    # This is the exact file used for classifier training — issue numbers are stable.
    mapped_path = Path("data/raw/pandas_mapped_issues.jsonl")
    if mapped_path.exists():
        exclude: set[int] = {
            json.loads(l)["number"]
            for l in mapped_path.read_text().splitlines()
            if l.strip()
        }
        log.info("fetch.classifier_exclusion", excluding=len(exclude))
    else:
        exclude = set()
        log.warning("fetch.no_classifier_file", hint="Leakage exclusion skipped — pandas_mapped_issues.jsonl not found")

    all_results: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=30.0) as client:
        for canonical, raw_labels in CLASS_LABELS.items():
            # Exclude numbers already collected in earlier classes too
            already_seen = {r["number"] for r in all_results}
            issues = await fetch_class(
                client, github_token, canonical, raw_labels,
                target=args.target_per_class,
                exclude_numbers=exclude | already_seen,
            )
            all_results.extend(issues)
            log.info("fetch.running_total", total=len(all_results))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        for issue in all_results:
            fh.write(json.dumps(issue, ensure_ascii=False) + "\n")

    # Print class balance summary
    from collections import Counter
    counts = Counter(r["canonical_label"] for r in all_results)
    log.info("fetch.done", total=len(all_results), output=str(args.output), balance=dict(counts))


if __name__ == "__main__":
    asyncio.run(main())
