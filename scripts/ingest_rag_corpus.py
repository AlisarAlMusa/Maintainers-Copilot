"""Ingest RAG corpus into Postgres (pgvector).

Two sources:
  A) Resolved pandas issues — read from data/raw/rag_issues.jsonl produced by
     scripts/fetch_pandas_issues.py  (run that first).
  B) Pandas markdown documentation files — fetched live from GitHub.

Each issue produces up to 3 chunks (DECISIONS.md D1):
  issue_body        ← title + body
  maintainer_answer ← first maintainer comment
  resolution        ← last closing comment when different from the answer

Run:
    python -m scripts.fetch_pandas_issues   # fetch issues first
    python -m scripts.ingest_rag_corpus     # then ingest

Secrets (database_url, azure_openai_*, github_token) come from Vault.
Non-secret config (LOCAL_VAULT_ADDR, VAULT_TOKEN, DB_HOST) come from .env.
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


def _configure_logging() -> None:
    """Human-readable console output for scripts — not JSON."""
    import logging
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


async def _fetch_vault_secrets(vault_addr: str, vault_token: str) -> dict[str, str]:
    """Fetch DB, Azure OpenAI, and GitHub secrets from Vault KV v2."""
    paths = [
        "maintainers-copilot/db",
        "maintainers-copilot/azure-openai",
        "maintainers-copilot/github",
    ]
    secrets: dict[str, str] = {}
    try:
        async with httpx.AsyncClient(
            base_url=vault_addr,
            headers={"X-Vault-Token": vault_token},
            timeout=10.0,
        ) as client:
            for path in paths:
                resp = await client.get(f"/v1/secret/data/{path}")
                if resp.status_code == 404:
                    log.warning("vault.secret.missing", path=path)
                    continue
                resp.raise_for_status()
                data = resp.json()["data"]["data"]
                secrets.update({k: str(v) for k, v in data.items() if v})
                log.info("vault.secret.loaded", path=path, keys=list(data.keys()))
    except httpx.HTTPError as exc:
        log.error("vault.unreachable", error=str(exc), hint="Is Docker running? LOCAL_VAULT_ADDR correct?")
        sys.exit(1)
    return secrets

REPO = "pandas-dev/pandas"
GITHUB_API = "https://api.github.com"

# Maps raw GitHub labels → canonical classifier labels (from DECISIONS.md)
_LABEL_MAP: dict[str, str] = {
    "Bug": "bug", "Regression": "bug",
    "Enhancement": "feature", "Feature": "feature",
    "API Design": "feature", "PDEP": "feature",
    "Change Default Keyword/Option Request": "feature",
    "Docs": "docs", "Documentation": "docs",
    "Usage Question": "question", "Question": "question",
}


def canonical_label(raw_labels: list[str]) -> str | None:
    """Return the canonical label for a list of raw GitHub labels, or None if unmapped."""
    precedence = ["question", "docs", "bug", "feature"]
    mapped = {_LABEL_MAP[l] for l in raw_labels if l in _LABEL_MAP}
    for label in precedence:
        if label in mapped:
            return label
    return None
EMBED_BATCH_SIZE = 50
MAX_CHUNK_TOKENS = 400   # rough token estimate (chars / 4)
MAX_SECTION_CHARS = MAX_CHUNK_TOKENS * 4

RAG_ISSUES_PATH = Path("data/raw/rag_issues.jsonl")

# ---------------------------------------------------------------------------
# Issue loader  (fetch was done by scripts/fetch_pandas_issues.py)
# ---------------------------------------------------------------------------

def load_rag_issues(path: Path) -> list[dict[str, Any]]:
    """Load pre-fetched RAG issues from JSONL.

    No classifier exclusion — RAG does retrieval not training, so overlap is
    fine. Only the RAG golden eval set must not overlap with the corpus.
    """
    if not path.exists():
        log.error(
            "ingest.missing_issues_file",
            path=str(path),
            hint="Run: python -m scripts.fetch_pandas_issues",
        )
        sys.exit(1)

    issues = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    log.info("ingest.issues_loaded", total=len(issues))
    return issues


def _github_headers(token: str) -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _strip_rst_directives(text: str) -> str:
    """Remove common RST directives that add noise but keep prose content."""
    text = re.sub(r"\.\. \S+::.*\n([ \t]+.+\n)*", "", text)   # directives + options
    text = re.sub(r"^\s*:[\w-]+:.*$", "", text, flags=re.MULTILINE)  # field lists
    text = re.sub(r"`[^`]+`_?", lambda m: m.group().strip("`").split("<")[0], text)  # links
    return text.strip()


async def _list_doc_files_in_dir(
    client: httpx.AsyncClient,
    path: str,
    github_token: str,
    collected: list[str],
    depth: int = 0,
) -> None:
    """Recursively list .md and .rst doc files under a GitHub repo directory."""
    if depth > 3 or len(collected) >= 80:
        return
    try:
        resp = await client.get(
            f"{GITHUB_API}/repos/{REPO}/contents/{path}",
            headers=_github_headers(github_token),
        )
        resp.raise_for_status()
    except httpx.HTTPError:
        return
    for item in resp.json():
        if len(collected) >= 80:
            break
        if item["type"] == "file" and item["name"].endswith((".md", ".rst")):
            if "whatsnew" not in item["path"].lower() and "CHANGELOG" not in item["path"]:
                collected.append(item["path"])
        elif item["type"] == "dir" and item["name"] not in {"whatsnew", "_static", "sphinxext"}:
            await _list_doc_files_in_dir(client, item["path"], github_token, collected, depth + 1)
        await asyncio.sleep(0.02)


async def fetch_pandas_docs(client: httpx.AsyncClient, github_token: str) -> list[dict[str, str]]:
    """Fetch markdown and RST doc files from pandas repo using directory traversal."""
    doc_paths: list[str] = []
    for doc_dir in ["doc/source", "doc"]:
        await _list_doc_files_in_dir(client, doc_dir, github_token, doc_paths)
        if doc_paths:
            break

    log.info("corpus.docs_found", count=len(doc_paths))

    docs: list[dict[str, str]] = []
    for i, path in enumerate(doc_paths):
        try:
            resp = await client.get(
                f"{GITHUB_API}/repos/{REPO}/contents/{path}",
                headers=_github_headers(github_token),
            )
            resp.raise_for_status()
            content_b64 = resp.json().get("content", "")
            content = base64.b64decode(content_b64).decode("utf-8", errors="replace")
            if path.endswith(".rst"):
                content = _strip_rst_directives(content)
            docs.append({"path": path, "content": content})
        except httpx.HTTPError:
            pass
        if (i + 1) % 20 == 0:
            log.info("corpus.docs_progress", done=i + 1, total=len(doc_paths))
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
    raw_labels = issue.get("labels") or []
    raw_labels = [l if isinstance(l, str) else l.get("name", "") for l in raw_labels]
    first = raw_labels[0] if raw_labels else ""
    clabel = canonical_label(raw_labels)
    base_meta = {
        "repo": REPO,
        "source_type": "resolved_issue",
        "source_url": issue.get("html_url", ""),
        "issue_number": number,
        "label": first,
        "canonical_label": clabel,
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
            VALUES (:source_type, :source_url, :repo, :title, CAST(:metadata AS jsonb))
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
                VALUES (:doc_id, :chunk_type, :content, CAST(:embedding AS vector), CAST(:metadata AS jsonb))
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
    _configure_logging()

    # ── Non-secret config from .env ───────────────────────────────────────────
    vault_addr = os.environ.get("LOCAL_VAULT_ADDR", "http://localhost:8200")
    vault_token = os.environ.get("VAULT_TOKEN", "dev-root-token")
    db_host = os.environ.get("DB_HOST", "localhost")

    log.info("ingest.start", vault_addr=vault_addr)

    # ── Secrets from Vault ────────────────────────────────────────────────────
    secrets = await _fetch_vault_secrets(vault_addr, vault_token)

    raw_database_url = secrets.get("database_url", "")
    if not raw_database_url:
        log.error("vault.missing_key", key="database_url")
        sys.exit(1)
    database_url = raw_database_url.replace("@db:", f"@{db_host}:")

    azure_endpoint = secrets.get("azure_openai_endpoint", "")
    azure_key = secrets.get("azure_openai_api_key", "")
    azure_version = secrets.get("azure_openai_api_version", "2024-02-01")
    azure_embedding_deployment = secrets.get("azure_openai_embedding_deployment", "text-embedding-3-small")
    github_token = secrets.get("github_token", "")

    if not azure_endpoint or not azure_key:
        log.error("corpus.missing_azure_config", hint="Set VAULT_SECRET_AZURE_OPENAI_* in .env and restart Docker")
        sys.exit(1)

    if not github_token:
        log.warning("corpus.no_github_token", hint="Set VAULT_SECRET_GITHUB_TOKEN in .env — rate limits will apply")

    embed_url = (
        f"{azure_endpoint.rstrip('/')}/openai/deployments/{azure_embedding_deployment}"
        f"/embeddings?api-version={azure_version}"
    )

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
                # Part A: issues (pre-fetched by scripts/fetch_pandas_issues.py)
                issues = load_rag_issues(RAG_ISSUES_PATH)
                log.info("ingest.issues_start", total=len(issues))
                for i, issue in enumerate(issues):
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
                    if (i + 1) % 50 == 0:
                        log.info("ingest.issues_progress", done=i + 1, total=len(issues), chunks_so_far=num_chunks)

                # Part B: docs
                docs = await fetch_pandas_docs(http, github_token)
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
