"""Fill in reference_issue_number and reference_answer for each golden set entry.

For each query in data/golden/rag_golden.jsonl this script:
  1. Embeds the query via Azure OpenAI.
  2. Runs a dense similarity search against the ingested chunks table.
  3. Finds the top-1 maintainer_answer chunk (preferred) or any chunk.
  4. Writes the source issue number and chunk content back into the golden file.

Run AFTER the corpus has been fully ingested:
    python -m scripts.build_golden_refs

Secrets come from Vault (via LOCAL_VAULT_ADDR).
Non-secret config (LOCAL_VAULT_ADDR, VAULT_TOKEN, DB_HOST) come from .env.

The script is idempotent — it skips entries that already have a reference,
so you can re-run it safely if ingestion adds new issues.

Pass --overwrite to force-refresh all entries even if already filled.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import httpx
import structlog
from dotenv import load_dotenv  # type: ignore[import-untyped]
from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import create_async_engine

GOLDEN_PATH = Path("data/golden/rag_golden.jsonl")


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


async def _fetch_vault_secrets(vault_addr: str, vault_token: str) -> dict[str, str]:
    paths = ["maintainers-copilot/db", "maintainers-copilot/azure-openai"]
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
    except httpx.HTTPError as exc:
        log.error("vault.unreachable", error=str(exc))
        sys.exit(1)
    return secrets


async def _embed(client: httpx.AsyncClient, text: str, url: str, api_key: str) -> list[float]:
    resp = await client.post(
        url,
        json={"input": [text], "dimensions": 1536},
        headers={"api-key": api_key},
    )
    resp.raise_for_status()
    return resp.json()["data"][0]["embedding"]


async def _find_best_chunk(
    conn,
    embedding: list[float],
    candidate_limit: int = 10,
) -> dict | None:
    """Return the best matching chunk, preferring maintainer_answer chunks."""
    emb_str = "[" + ",".join(str(v) for v in embedding) + "]"

    # Try to find a maintainer_answer chunk first — it's the most authoritative
    result = await conn.execute(
        sa_text(
            """
            SELECT
                c.content,
                c.metadata->>'issue_number' AS issue_number,
                c.metadata->>'source_url'   AS source_url,
                c.chunk_type,
                1 - (c.embedding <=> :emb::vector) AS similarity
            FROM chunks c
            WHERE c.chunk_type = 'maintainer_answer'
            ORDER BY c.embedding <=> :emb::vector
            LIMIT :lim
            """
        ),
        {"emb": emb_str, "lim": candidate_limit},
    )
    rows = result.fetchall()

    if not rows:
        # Fall back to any chunk type
        result = await conn.execute(
            sa_text(
                """
                SELECT
                    c.content,
                    c.metadata->>'issue_number' AS issue_number,
                    c.metadata->>'source_url'   AS source_url,
                    c.chunk_type,
                    1 - (c.embedding <=> :emb::vector) AS similarity
                FROM chunks c
                ORDER BY c.embedding <=> :emb::vector
                LIMIT :lim
                """
            ),
            {"emb": emb_str, "lim": candidate_limit},
        )
        rows = result.fetchall()

    if not rows:
        return None

    best = rows[0]
    return {
        "content": best[0],
        "issue_number": int(best[1]) if best[1] else None,
        "source_url": best[2],
        "chunk_type": best[3],
        "similarity": float(best[4]),
    }


async def main() -> None:
    load_dotenv()
    _configure_logging()

    parser = argparse.ArgumentParser(description="Fill ground-truth references into the RAG golden set.")
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Re-fill entries that already have a reference (default: skip them)",
    )
    parser.add_argument(
        "--min-similarity", type=float, default=0.75,
        help="Minimum cosine similarity to accept a chunk as a reference (default: 0.75)",
    )
    args = parser.parse_args()

    if not GOLDEN_PATH.exists():
        log.error("golden.missing", path=str(GOLDEN_PATH))
        sys.exit(1)

    vault_addr = os.environ.get("LOCAL_VAULT_ADDR", "http://localhost:8200")
    vault_token = os.environ.get("VAULT_TOKEN", "dev-root-token")
    db_host = os.environ.get("DB_HOST", "localhost")

    secrets = await _fetch_vault_secrets(vault_addr, vault_token)

    raw_db_url = secrets.get("database_url", "")
    if not raw_db_url:
        log.error("vault.missing_key", key="database_url")
        sys.exit(1)
    database_url = raw_db_url.replace("@db:", f"@{db_host}:")

    azure_endpoint = secrets.get("azure_openai_endpoint", "")
    azure_key = secrets.get("azure_openai_api_key", "")
    azure_version = secrets.get("azure_openai_api_version", "2024-02-01")
    azure_embedding = secrets.get("azure_openai_embedding_deployment", "text-embedding-3-small")

    if not azure_endpoint or not azure_key:
        log.error("build.missing_azure", hint="Set VAULT_SECRET_AZURE_OPENAI_* in .env and restart Docker")
        sys.exit(1)

    embed_url = (
        f"{azure_endpoint.rstrip('/')}/openai/deployments/{azure_embedding}"
        f"/embeddings?api-version={azure_version}"
    )

    entries = [
        json.loads(line)
        for line in GOLDEN_PATH.read_text().splitlines()
        if line.strip()
    ]
    log.info("build.start", total=len(entries), overwrite=args.overwrite)

    engine = create_async_engine(database_url, pool_pre_ping=True)
    updated = 0
    skipped = 0
    low_sim = 0

    async with httpx.AsyncClient(timeout=30.0) as http:
        async with engine.connect() as conn:
            # Sanity check: ensure the corpus has been ingested
            count_result = await conn.execute(sa_text("SELECT COUNT(*) FROM chunks"))
            chunk_count = count_result.scalar()
            if chunk_count == 0:
                log.error(
                    "build.corpus_empty",
                    hint="Run python -m scripts.ingest_rag_corpus first",
                )
                sys.exit(1)
            log.info("build.corpus_size", chunks=chunk_count)

            for entry in entries:
                if entry.get("reference_issue_number") and not args.overwrite:
                    skipped += 1
                    continue

                query = entry["query"]
                try:
                    embedding = await _embed(http, query, embed_url, azure_key)
                except httpx.HTTPError as exc:
                    log.warning("build.embed_failed", id=entry["id"], error=str(exc))
                    continue

                best = await _find_best_chunk(conn, embedding)
                if best is None:
                    log.warning("build.no_match", id=entry["id"], query=query[:60])
                    continue

                if best["similarity"] < args.min_similarity:
                    log.warning(
                        "build.low_similarity",
                        id=entry["id"],
                        similarity=round(best["similarity"], 3),
                        threshold=args.min_similarity,
                        chunk_preview=best["content"][:80],
                    )
                    low_sim += 1
                    # Still write it — low similarity is worth inspecting, not silently dropping
                    entry["reference_low_confidence"] = True

                entry["reference_issue_number"] = best["issue_number"]
                entry["reference_answer"] = best["content"]
                entry["reference_chunk_type"] = best["chunk_type"]
                entry["reference_similarity"] = round(best["similarity"], 4)
                entry.pop("reference_low_confidence", None)
                if best["similarity"] < args.min_similarity:
                    entry["reference_low_confidence"] = True

                updated += 1
                log.info(
                    "build.matched",
                    id=entry["id"],
                    issue=best["issue_number"],
                    similarity=round(best["similarity"], 3),
                    chunk_type=best["chunk_type"],
                )

                await asyncio.sleep(0.05)  # stay within Azure rate limits

    # Write updated golden file (in-place)
    GOLDEN_PATH.write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n"
    )

    await engine.dispose()

    log.info(
        "build.done",
        updated=updated,
        skipped_already_filled=skipped,
        low_confidence=low_sim,
        path=str(GOLDEN_PATH),
    )
    if low_sim:
        log.warning(
            "build.review_needed",
            count=low_sim,
            hint="Entries with reference_low_confidence=true need manual review",
        )


if __name__ == "__main__":
    asyncio.run(main())
