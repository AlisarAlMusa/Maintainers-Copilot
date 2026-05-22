"""Compare two embedding models on the RAG golden set using naive dense-only retrieval.

Models compared:
  - text-embedding-3-small  (default, newer)
  - text-embedding-ada-002  (legacy baseline)

Metric: hit@5 — is any relevant chunk (by keyword overlap) in the top-5 results?

Results logged to MLflow experiment 'rag-embedding-comparison'.
Winner recorded to stdout and should be copied to DECISIONS.md.

Run:
    python scripts/compare_embeddings.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx
import mlflow
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

log = structlog.get_logger(__name__)

MODELS_TO_COMPARE = [
    "text-embedding-3-small",
    "text-embedding-ada-002",
]
TOP_K = 5
GOLDEN_PATH = Path("data/golden/rag_golden.jsonl")


async def embed_query(
    client: httpx.AsyncClient,
    text_: str,
    url: str,
    api_key: str,
) -> list[float]:
    resp = await client.post(
        url,
        json={"input": [text_], "dimensions": 1536},
        headers={"api-key": api_key},
    )
    resp.raise_for_status()
    return resp.json()["data"][0]["embedding"]


async def dense_search_raw(
    conn: object,
    embedding: list[float],
    top_k: int,
) -> list[dict]:
    from sqlalchemy import text as sa_text
    emb_str = "[" + ",".join(str(v) for v in embedding) + "]"
    result = await conn.execute(  # type: ignore[union-attr]
        sa_text(
            """
            SELECT id, content, metadata,
                   1 - (embedding <=> :emb::vector) AS score
            FROM chunks
            ORDER BY embedding <=> :emb::vector
            LIMIT :top_k
            """
        ),
        {"emb": emb_str, "top_k": top_k},
    )
    return [
        {"id": row[0], "content": row[1], "metadata": row[2], "score": float(row[3])}
        for row in result.fetchall()
    ]


def hit_at_k(results: list[dict], keywords: list[str], k: int = 5) -> bool:
    for chunk in results[:k]:
        content_lower = chunk["content"].lower()
        if any(kw.lower() in content_lower for kw in keywords):
            return True
    return False


def reciprocal_rank(results: list[dict], keywords: list[str], k: int = 10) -> float:
    for i, chunk in enumerate(results[:k]):
        content_lower = chunk["content"].lower()
        if any(kw.lower() in content_lower for kw in keywords):
            return 1.0 / (i + 1)
    return 0.0


async def evaluate_model(
    model_name: str,
    golden_queries: list[dict],
    engine: object,
    azure_endpoint: str,
    azure_key: str,
    azure_version: str,
) -> dict[str, float]:
    embed_url = (
        f"{azure_endpoint.rstrip('/')}/openai/deployments/{model_name}"
        f"/embeddings?api-version={azure_version}"
    )
    hits = 0
    rr_sum = 0.0
    latencies: list[float] = []

    async with httpx.AsyncClient(timeout=30) as http:
        async with engine.connect() as conn:  # type: ignore[union-attr]
            for entry in golden_queries:
                query = entry["query"]
                keywords = entry.get("expected_keywords", [])
                t0 = time.time()
                embedding = await embed_query(http, query, embed_url, azure_key)
                results = await dense_search_raw(conn, embedding, TOP_K * 2)
                latency = time.time() - t0
                latencies.append(latency)
                if hit_at_k(results, keywords, TOP_K):
                    hits += 1
                rr_sum += reciprocal_rank(results, keywords)

    n = len(golden_queries)
    return {
        "hit_at_5": hits / n if n else 0.0,
        "mrr_at_10": rr_sum / n if n else 0.0,
        "mean_latency_ms": (sum(latencies) / len(latencies) * 1000) if latencies else 0.0,
    }


async def main() -> None:
    from dotenv import load_dotenv  # type: ignore[import-untyped]
    load_dotenv()

    if not GOLDEN_PATH.exists():
        log.error("compare.golden_set_missing", path=str(GOLDEN_PATH))
        sys.exit(1)

    golden_queries = [json.loads(line) for line in GOLDEN_PATH.read_text().splitlines() if line.strip()]
    log.info("compare.golden_loaded", count=len(golden_queries))

    database_url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/maintainers_copilot")
    azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
    azure_key = os.environ.get("AZURE_OPENAI_API_KEY", "")
    azure_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-01")

    if not azure_endpoint or not azure_key:
        log.error("compare.missing_azure_config")
        sys.exit(1)

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("rag-embedding-comparison")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    scores: dict[str, dict[str, float]] = {}

    for model_name in MODELS_TO_COMPARE:
        log.info("compare.evaluating", model=model_name)
        with mlflow.start_run(run_name=model_name):
            mlflow.log_param("model", model_name)
            mlflow.log_param("top_k", TOP_K)
            mlflow.log_param("golden_set_size", len(golden_queries))

            metrics = await evaluate_model(
                model_name, golden_queries, engine, azure_endpoint, azure_key, azure_version
            )
            mlflow.log_metrics(metrics)
            scores[model_name] = metrics
            log.info("compare.result", model=model_name, **metrics)

    await engine.dispose()

    # Print comparison table
    print("\n=== Embedding Model Comparison ===")
    print(f"{'Model':<40} {'hit@5':>8} {'MRR@10':>8} {'latency(ms)':>12}")
    print("-" * 72)
    for model, m in scores.items():
        print(f"{model:<40} {m['hit_at_5']:>8.3f} {m['mrr_at_10']:>8.3f} {m['mean_latency_ms']:>12.1f}")

    winner = max(scores, key=lambda m: scores[m]["hit_at_5"])
    print(f"\nWinner: {winner}  (hit@5={scores[winner]['hit_at_5']:.3f})")
    print("→ Copy this to DECISIONS.md D2 with the numbers above.")


if __name__ == "__main__":
    asyncio.run(main())
