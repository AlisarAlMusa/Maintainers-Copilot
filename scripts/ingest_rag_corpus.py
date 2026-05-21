"""Ingest RAG corpus into Postgres.

Two sources:
  A) Closed pandas GitHub issues (held-out from classifier training) with maintainer answers.
  B) Pandas markdown documentation files.

Run:
    python scripts/ingest_rag_corpus.py

Requires: GITHUB_TOKEN, AZURE_OPENAI_* env vars (or .env file), DATABASE_URL pointing
to a running Postgres instance with the 0002 migration applied.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import mlflow
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

log = structlog.get_logger(__name__)

REPO = "pandas-dev/pandas"
GITHUB_API = "https://api.github.com"
MAINTAINER_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}
EMBED_BATCH_SIZE = 50
MAX_CHUNK_TOKENS = 400   # rough token estimate (chars / 4)
MAX_SECTION_CHARS = MAX_CHUNK_TOKENS * 4

# ---------------------------------------------------------------------------
# GitHub helpers
# ---------------------------------------------------------------------------

def _github_headers() -> dict[str, str]:
    token = os.environ.get("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def fetch_held_out_issues(
    client: httpx.AsyncClient,
    known_numbers: set[int],
    target: int = 600,
) -> list[dict[str, Any]]:
    """Fetch closed issues not in classifier training set and with maintainer answers."""
    issues: list[dict[str, Any]] = []
    page = 1
    while len(issues) < target:
        resp = await client.get(
            f"{GITHUB_API}/repos/{REPO}/issues",
            params={"state": "closed", "per_page": 100, "page": page, "sort": "updated"},
            headers=_github_headers(),
        )
        if resp.status_code == 403:
            log.warning("github.rate_limited")
            break
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for issue in batch:
            if "pull_request" in issue:
                continue
            if issue["number"] in known_numbers:
                continue
            issues.append(issue)
        page += 1
        await asyncio.sleep(0.1)

    log.info("corpus.issues_fetched_raw", count=len(issues))

    # Fetch comments for each issue to find maintainer answers
    enriched: list[dict[str, Any]] = []
    for issue in issues:
        comments_url = issue["comments_url"]
        try:
            resp = await client.get(comments_url, headers=_github_headers())
            resp.raise_for_status()
        except httpx.HTTPError:
            continue
        comments = resp.json()
        maintainer_answer = next(
            (c["body"] for c in comments if c.get("author_association") in MAINTAINER_ASSOCIATIONS),
            None,
        )
        if not maintainer_answer:
            continue
        resolution = comments[-1]["body"] if comments and comments[-1]["body"] != maintainer_answer else None
        issue["maintainer_answer"] = maintainer_answer
        issue["resolution"] = resolution
        enriched.append(issue)
        if len(enriched) >= target:
            break
        await asyncio.sleep(0.05)

    log.info("corpus.issues_with_answers", count=len(enriched))
    return enriched


async def fetch_pandas_docs(client: httpx.AsyncClient) -> list[dict[str, str]]:
    """Fetch markdown doc files from pandas repo."""
    resp = await client.get(
        f"{GITHUB_API}/repos/{REPO}/git/trees/main",
        params={"recursive": "1"},
        headers=_github_headers(),
    )
    resp.raise_for_status()
    tree = resp.json().get("tree", [])

    md_files = [
        item for item in tree
        if item["type"] == "blob"
        and item["path"].endswith(".md")
        and item["path"].startswith("doc/")
        and "CHANGELOG" not in item["path"]
        and "whatsnew" not in item["path"].lower()
    ]
    log.info("corpus.docs_found", count=len(md_files))

    docs: list[dict[str, str]] = []
    for item in md_files[:80]:   # cap at 80 files to stay within rate limits
        try:
            resp = await client.get(
                f"{GITHUB_API}/repos/{REPO}/contents/{item['path']}",
                headers=_github_headers(),
            )
            resp.raise_for_status()
            content_b64 = resp.json().get("content", "")
            content = base64.b64decode(content_b64).decode("utf-8", errors="replace")
            docs.append({"path": item["path"], "content": content})
        except httpx.HTTPError:
            pass
        await asyncio.sleep(0.05)

    log.info("corpus.docs_fetched", count=len(docs))
    return docs


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def _split_markdown_sections(text: str, section_title: str = "") -> list[tuple[str, str]]:
    """Return (title, content) pairs split on ## / ### headings."""
    heading_pattern = re.compile(r"^(#{2,3})\s+(.+)$", re.MULTILINE)
    positions = [(m.start(), m.group(2)) for m in heading_pattern.finditer(text)]

    if not positions:
        return [(section_title, text.strip())] if text.strip() else []

    sections: list[tuple[str, str]] = []
    for i, (start, title) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(text)
        chunk = text[start:end].strip()
        if not chunk:
            continue
        # If section is too long, split on paragraphs
        if len(chunk) > MAX_SECTION_CHARS:
            paragraphs = [p.strip() for p in chunk.split("\n\n") if p.strip()]
            current = ""
            for para in paragraphs:
                if len(current) + len(para) > MAX_SECTION_CHARS and current:
                    sections.append((title, current.strip()))
                    current = para
                else:
                    current = current + "\n\n" + para if current else para
            if current:
                sections.append((title, current.strip()))
        else:
            sections.append((title, chunk))

    return sections


def chunks_from_issue(issue: dict[str, Any]) -> list[dict[str, Any]]:
    """Return chunk dicts for a single issue (up to 3 chunks)."""
    number = issue["number"]
    label = (issue.get("labels") or [{}])[0].get("name", "") if issue.get("labels") else ""
    base_meta = {
        "repo": REPO,
        "source_type": "resolved_issue",
        "source_url": issue.get("html_url", ""),
        "issue_number": number,
        "label": label,
    }
    result: list[dict[str, Any]] = []

    body = (issue.get("body") or "").strip()
    if body:
        result.append({
            "chunk_type": "issue_body",
            "content": f"{issue['title']}\n\n{body}",
            "metadata": {**base_meta, "chunk_type": "issue_body"},
        })

    answer = (issue.get("maintainer_answer") or "").strip()
    if answer:
        result.append({
            "chunk_type": "maintainer_answer",
            "content": answer,
            "metadata": {**base_meta, "chunk_type": "maintainer_answer", "author_association": "MEMBER"},
        })

    resolution = (issue.get("resolution") or "").strip()
    if resolution and resolution != answer:
        result.append({
            "chunk_type": "resolution",
            "content": resolution,
            "metadata": {**base_meta, "chunk_type": "resolution"},
        })

    return result


def chunks_from_doc(doc: dict[str, str]) -> list[dict[str, Any]]:
    sections = _split_markdown_sections(doc["content"], section_title=doc["path"])
    result: list[dict[str, Any]] = []
    for title, content in sections:
        if len(content) < 50:
            continue
        result.append({
            "chunk_type": "doc_section",
            "content": content,
            "metadata": {
                "repo": REPO,
                "source_type": "docs",
                "source_url": f"https://github.com/{REPO}/blob/main/{doc['path']}",
                "section_title": title,
                "chunk_type": "doc_section",
            },
        })
    return result


# ---------------------------------------------------------------------------
# Embedding (Azure OpenAI)
# ---------------------------------------------------------------------------

async def embed_batch(
    client: httpx.AsyncClient,
    texts: list[str],
    url: str,
    api_key: str,
    dimensions: int = 1536,
) -> list[list[float]]:
    payload = {"input": texts, "dimensions": dimensions}
    resp = await client.post(url, json=payload, headers={"api-key": api_key})
    resp.raise_for_status()
    items = sorted(resp.json()["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in items]


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

async def upsert_document_and_chunks(
    conn: Any,
    source_type: str,
    source_url: str,
    title: str,
    chunks: list[dict[str, Any]],
    embeddings: list[list[float]],
) -> None:
    result = await conn.execute(
        text(
            """
            INSERT INTO documents (source_type, source_url, repo, title, metadata)
            VALUES (:source_type, :source_url, :repo, :title, :metadata::jsonb)
            ON CONFLICT (source_url) DO UPDATE SET title = EXCLUDED.title
            RETURNING id
            """
        ),
        {
            "source_type": source_type,
            "source_url": source_url,
            "repo": REPO,
            "title": title,
            "metadata": "{}",
        },
    )
    row = result.fetchone()
    doc_id = row[0]

    for chunk, embedding in zip(chunks, embeddings, strict=True):
        emb_str = "[" + ",".join(str(v) for v in embedding) + "]"
        await conn.execute(
            text(
                """
                INSERT INTO chunks (document_id, chunk_type, content, embedding, metadata)
                VALUES (:doc_id, :chunk_type, :content, :embedding::vector, :metadata::jsonb)
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "doc_id": doc_id,
                "chunk_type": chunk["chunk_type"],
                "content": chunk["content"],
                "embedding": emb_str,
                "metadata": json.dumps(chunk["metadata"]),
            },
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    from dotenv import load_dotenv  # type: ignore[import-untyped]
    load_dotenv()

    # why not using Settings class? This script is a one-off and we want to avoid loading unnecessary config and dependencies (e.g. MLflow for classifier loading) —
    database_url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/maintainers_copilot")
    azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
    azure_key = os.environ.get("AZURE_OPENAI_API_KEY", "")
    azure_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-01")
    azure_embedding_deployment = os.environ.get("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")

    if not azure_endpoint or not azure_key:
        log.error("corpus.missing_azure_config")
        sys.exit(1)

    embed_url = (
        f"{azure_endpoint.rstrip('/')}/openai/deployments/{azure_embedding_deployment}"
        f"/embeddings?api-version={azure_version}"
    )

    # Load classifier training issue numbers to exclude (held-out policy)
    known_numbers: set[int] = set()
    for split in ("train", "val", "test"):
        csv_path = Path(f"data/processed/{split}.csv")
        if csv_path.exists():
            import csv
            with open(csv_path) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if "number" in row:
                        known_numbers.add(int(row["number"]))
    log.info("corpus.excluded_numbers", count=len(known_numbers))

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("rag-corpus-ingestion")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    start = time.time()
    num_chunks = 0
    num_docs = 0

    with mlflow.start_run(run_name=f"ingest-{azure_embedding_deployment}"):
        mlflow.log_param("embedding_model", azure_embedding_deployment)
        mlflow.log_param("repo", REPO)

        async with httpx.AsyncClient(timeout=30) as http:
            async with engine.connect() as conn:
                # Part A: issues
                issues = await fetch_held_out_issues(http, known_numbers, target=600)
                for issue in issues:
                    chunks = chunks_from_issue(issue)
                    if not chunks:
                        continue
                    texts = [c["content"] for c in chunks]
                    try:
                        embeddings = await embed_batch(http, texts, embed_url, azure_key)
                    except httpx.HTTPError as exc:
                        log.warning("corpus.embed_failed", issue=issue["number"], error=str(exc))
                        continue
                    source_url = issue.get("html_url", f"https://github.com/{REPO}/issues/{issue['number']}")
                    await upsert_document_and_chunks(
                        conn,
                        source_type="resolved_issue",
                        source_url=source_url,
                        title=issue["title"],
                        chunks=chunks,
                        embeddings=embeddings,
                    )
                    num_docs += 1
                    num_chunks += len(chunks)

                # Part B: docs
                docs = await fetch_pandas_docs(http)
                for doc in docs:
                    chunks = chunks_from_doc(doc)
                    if not chunks:
                        continue
                    # Batch embed
                    all_texts = [c["content"] for c in chunks]
                    all_embeddings: list[list[float]] = []
                    for i in range(0, len(all_texts), EMBED_BATCH_SIZE):
                        batch_texts = all_texts[i : i + EMBED_BATCH_SIZE]
                        try:
                            batch_embs = await embed_batch(http, batch_texts, embed_url, azure_key)
                            all_embeddings.extend(batch_embs)
                        except httpx.HTTPError as exc:
                            log.warning("corpus.embed_doc_failed", path=doc["path"], error=str(exc))
                            break
                    else:
                        source_url = f"https://github.com/{REPO}/blob/main/{doc['path']}"
                        await upsert_document_and_chunks(
                            conn,
                            source_type="docs",
                            source_url=source_url,
                            title=doc["path"],
                            chunks=chunks,
                            embeddings=all_embeddings,
                        )
                        num_docs += 1
                        num_chunks += len(chunks)

                await conn.commit()

        duration = time.time() - start
        mlflow.log_metrics({
            "num_documents": num_docs,
            "num_chunks": num_chunks,
            "duration_seconds": duration,
        })
        log.info("corpus.ingestion_complete", docs=num_docs, chunks=num_chunks, duration_s=round(duration, 1))

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
