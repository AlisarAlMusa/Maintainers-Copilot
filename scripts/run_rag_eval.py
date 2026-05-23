"""RAG pipeline evaluation — per-pipeline eval datasets + RAGAS + DB storage.

What this script produces
-------------------------
eval_datasets/
  naive.jsonl                  — one line per golden query
  hybrid.jsonl
  hybrid_rewrite.jsonl
  hybrid_rewrite_rerank.jsonl

  Each line: { query_id, query, rewritten_query, retrieved_chunks,
               generated_answer, reference_answer, reference_issue_number }

eval_results/
  naive.json                   — { per_query: [...], avg: {...} }
  hybrid.json
  hybrid_rewrite.json
  hybrid_rewrite_rerank.json

  All four RAGAS metrics per query and as averages:
    faithfulness, answer_relevancy, context_recall, context_precision

Postgres (retrieved by Streamlit) — full pipeline only:
  eval_runs    — one row with aggregated metrics for hybrid_rewrite_rerank
  eval_results — one row per query with chunks, answer, per-query scores

Pipeline variants
-----------------
  naive                 dense-only, no rewrite, no rerank
  hybrid                dense+sparse fusion, no rewrite, no rerank
  hybrid_rewrite        dense+sparse, plain rewrite (no NER), no rerank
  hybrid_rewrite_rerank classify+NER → enriched rewrite → hybrid → rerank
                        (production-equivalent full pipeline)

Run
---
    python scripts/run_rag_eval.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path

import httpx
import mlflow
import structlog
import yaml
from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import create_async_engine

try:
    from ragas import EvaluationDataset, evaluate
    from ragas.metrics import answer_relevancy, context_precision, context_recall, faithfulness

    RAGAS_AVAILABLE = True
except ImportError:
    RAGAS_AVAILABLE = False

log = structlog.get_logger(__name__)

GOLDEN_PATH = Path("data/golden/rag_golden.jsonl")
THRESHOLDS_PATH = Path("eval_thresholds.yaml")
EVAL_DATASETS_DIR = Path("eval_datasets")
EVAL_RESULTS_DIR = Path("eval_results")

TOP_K = 5
RERANKER_CANDIDATES = 20
ALPHA = 0.7

PIPELINE_NAMES = ("naive", "hybrid", "hybrid_rewrite", "hybrid_rewrite_rerank")


# ---------------------------------------------------------------------------
# Vault
# ---------------------------------------------------------------------------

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
                log.info("vault.secret.loaded", path=path, keys=list(data.keys()))
    except httpx.HTTPError as exc:
        log.error("vault.unreachable", error=str(exc))
        sys.exit(1)
    return secrets


# ---------------------------------------------------------------------------
# Embedding + retrieval
# ---------------------------------------------------------------------------

async def embed(client: httpx.AsyncClient, text_: str, url: str, key: str) -> list[float]:
    resp = await client.post(
        url, json={"input": [text_], "dimensions": 1536}, headers={"api-key": key}
    )
    resp.raise_for_status()
    return resp.json()["data"][0]["embedding"]


def _norm(scores: list[float]) -> list[float]:
    lo, hi = min(scores, default=0.0), max(scores, default=1.0)
    span = (hi - lo) or 1.0
    return [(s - lo) / span for s in scores]


async def _dense_and_sparse(
    conn, query: str, embedding: list[float], n: int
) -> tuple[list[dict], list[dict]]:
    emb_str = "[" + ",".join(str(v) for v in embedding) + "]"
    dense_res = await conn.execute(
        sa_text(
            "SELECT id, content, 1-(embedding <=> CAST(:emb AS vector)) AS ds "
            "FROM chunks ORDER BY embedding <=> CAST(:emb AS vector) LIMIT :n"
        ),
        {"emb": emb_str, "n": n},
    )
    dense = [{"id": r[0], "content": r[1], "score": float(r[2])} for r in dense_res.fetchall()]

    sparse_res = await conn.execute(
        sa_text(
            "SELECT id, content, ts_rank_cd(content_tsv, plainto_tsquery('english', :q)) AS ss "
            "FROM chunks WHERE content_tsv @@ plainto_tsquery('english', :q) LIMIT :n"
        ),
        {"q": query, "n": n},
    )
    sparse = [{"id": r[0], "content": r[1], "score": float(r[2])} for r in sparse_res.fetchall()]
    return dense, sparse


def _fuse(dense: list[dict], sparse: list[dict], alpha: float = ALPHA) -> list[dict]:
    d_norm = _norm([c["score"] for c in dense])
    s_norm = _norm([c["score"] for c in sparse])
    fused: dict[int, tuple[dict, float]] = {}
    for c, n in zip(dense, d_norm, strict=True):
        fused[c["id"]] = (c, alpha * n)
    for c, n in zip(sparse, s_norm, strict=True):
        prev = fused.get(c["id"], (c, 0.0))
        fused[c["id"]] = (prev[0], prev[1] + (1 - alpha) * n)
    return [c for c, _ in sorted(fused.values(), key=lambda x: x[1], reverse=True)]


async def _rerank(query: str, chunks: list[dict], model_server_url: str) -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            resp = await http.post(
                f"{model_server_url}/rerank",
                json={"query": query, "candidates": [{"id": c["id"], "content": c["content"]} for c in chunks]},
            )
            resp.raise_for_status()
            ranked = sorted(resp.json()["results"], key=lambda r: r["score"], reverse=True)
            id_to_chunk = {c["id"]: c for c in chunks}
            return [id_to_chunk[r["id"]] for r in ranked if r["id"] in id_to_chunk]
    except httpx.HTTPError:
        return chunks


# ---------------------------------------------------------------------------
# Classify + NER
# ---------------------------------------------------------------------------

async def _classify_and_ner(
    http: httpx.AsyncClient, query: str, model_server_url: str
) -> tuple[str | None, list[str]]:
    words = query.split()
    title = " ".join(words[:6])
    body = " ".join(words[6:]) if len(words) > 6 else title
    try:
        classify_resp, ner_resp = await asyncio.gather(
            http.post(f"{model_server_url}/classify", json={"title": title, "body": body}, timeout=10),
            http.post(f"{model_server_url}/ner", json={"text": query}, timeout=10),
            return_exceptions=True,
        )
    except Exception:
        return None, []

    label = None
    if not isinstance(classify_resp, Exception) and classify_resp.status_code == 200:
        label = classify_resp.json().get("label")

    entities: list[str] = []
    if not isinstance(ner_resp, Exception) and ner_resp.status_code == 200:
        entities = [e["text"] for e in ner_resp.json().get("entities", [])]

    return label, entities


# ---------------------------------------------------------------------------
# Rewrite helpers
# ---------------------------------------------------------------------------

async def _rewrite(
    client: httpx.AsyncClient, query: str, chat_url: str, api_key: str
) -> str:
    if not chat_url or not api_key:
        return query
    payload = {
        "messages": [
            {"role": "system", "content": "You rewrite search queries for technical documentation retrieval. Return only the rewritten query."},
            {"role": "user", "content": f"Rewrite this query to be more specific and entity-rich:\n{query}"},
        ],
        "max_tokens": 128,
        "temperature": 0.0,
    }
    try:
        resp = await client.post(chat_url, json=payload, headers={"api-key": api_key})
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip() or query
    except httpx.HTTPError:
        return query


async def _enriched_rewrite(
    client: httpx.AsyncClient,
    query: str,
    label: str | None,
    entities: list[str],
    chat_url: str,
    api_key: str,
) -> str:
    if not chat_url or not api_key:
        return query
    enriched = ([f"issue_type:{label}"] if label else []) + entities
    entity_str = ", ".join(enriched[:10])
    user_content = (
        f"Entities: {entity_str}.\n\nRewrite this query to be more specific and entity-rich:\n{query}"
        if entity_str
        else f"Rewrite this query to be more specific and entity-rich:\n{query}"
    )
    payload = {
        "messages": [
            {"role": "system", "content": "You rewrite search queries for technical documentation retrieval. Return only the rewritten query."},
            {"role": "user", "content": user_content},
        ],
        "max_tokens": 128,
        "temperature": 0.0,
    }
    try:
        resp = await client.post(chat_url, json=payload, headers={"api-key": api_key})
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip() or query
    except httpx.HTTPError:
        return query


# ---------------------------------------------------------------------------
# Pipeline runners — each returns (chunks, rewritten_query, label, entities)
# ---------------------------------------------------------------------------

async def run_naive(conn, embedding: list[float], top_k: int) -> tuple[list[dict], str, None, list]:
    emb_str = "[" + ",".join(str(v) for v in embedding) + "]"
    result = await conn.execute(
        sa_text("SELECT id, content FROM chunks ORDER BY embedding <=> CAST(:emb AS vector) LIMIT :k"),
        {"emb": emb_str, "k": top_k},
    )
    chunks = [{"id": r[0], "content": r[1], "score": 0.0} for r in result.fetchall()]
    return chunks, "", None, []


async def run_hybrid(conn, query: str, embedding: list[float], top_k: int) -> tuple[list[dict], str, None, list]:
    dense, sparse = await _dense_and_sparse(conn, query, embedding, top_k * 4)
    return _fuse(dense, sparse)[:top_k], query, None, []


async def run_hybrid_rewrite(
    conn, client: httpx.AsyncClient, query: str, embedding: list[float],
    top_k: int, chat_url: str, api_key: str, embed_url: str,
) -> tuple[list[dict], str, None, list]:
    rewritten = await _rewrite(client, query, chat_url, api_key)
    if rewritten != query and embed_url and api_key:
        try:
            rewritten_emb = await embed(client, rewritten, embed_url, api_key)
        except httpx.HTTPError:
            rewritten_emb = embedding
    else:
        rewritten_emb = embedding
    dense, sparse = await _dense_and_sparse(conn, rewritten, rewritten_emb, top_k * 4)
    return _fuse(dense, sparse)[:top_k], rewritten, None, []


async def run_full_pipeline(
    conn, client: httpx.AsyncClient, query: str, embedding: list[float],
    top_k: int, chat_url: str, api_key: str, embed_url: str, model_server_url: str,
) -> tuple[list[dict], str, str | None, list[str]]:
    label, entities = await _classify_and_ner(client, query, model_server_url)
    rewritten = await _enriched_rewrite(client, query, label, entities, chat_url, api_key)
    if rewritten != query and embed_url and api_key:
        try:
            rewritten_emb = await embed(client, rewritten, embed_url, api_key)
        except httpx.HTTPError:
            rewritten_emb = embedding
    else:
        rewritten_emb = embedding
    dense, sparse = await _dense_and_sparse(conn, rewritten, rewritten_emb, RERANKER_CANDIDATES)
    fused = _fuse(dense, sparse)[:RERANKER_CANDIDATES]
    reranked = await _rerank(rewritten, fused, model_server_url)
    return reranked[:top_k], rewritten, label, entities


# ---------------------------------------------------------------------------
# Answer generation
# ---------------------------------------------------------------------------

async def _generate_answer(
    client: httpx.AsyncClient, query: str, contexts: list[str],
    chat_url: str, api_key: str,
) -> str:
    if not chat_url or not api_key or not contexts:
        return "No context available to generate answer."
    context_text = "\n\n---\n\n".join(c[:500] for c in contexts[:5])
    payload = {
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a helpful technical assistant. "
                    "Answer the question using only the provided context. "
                    "Be concise."
                ),
            },
            {"role": "user", "content": f"Context:\n{context_text}\n\nQuestion: {query}"},
        ],
        "max_tokens": 256,
        "temperature": 0.0,
    }
    try:
        resp = await client.post(chat_url, json=payload, headers={"api-key": api_key})
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip() or "No answer generated."
    except httpx.HTTPError:
        return "Unable to generate answer."


# ---------------------------------------------------------------------------
# RAGAS evaluation
# ---------------------------------------------------------------------------

async def run_ragas(
    samples: list[dict],
    azure_endpoint: str,
    azure_key: str,
    azure_version: str,
    azure_judge: str,
    azure_embedding: str,
) -> tuple[list[dict], dict]:
    """Run RAGAS on samples list. Returns (per_query_scores, avg_scores)."""
    if not RAGAS_AVAILABLE or not azure_key or not azure_endpoint:
        log.warning("ragas.skipped", reason="not available or no azure config")
        return [], {}

    try:
        from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings

        ragas_llm = AzureChatOpenAI(
            azure_deployment=azure_judge,
            azure_endpoint=azure_endpoint,
            api_key=azure_key,
            openai_api_version=azure_version,
        )
        ragas_embeddings = AzureOpenAIEmbeddings(
            azure_deployment=azure_embedding,
            azure_endpoint=azure_endpoint,
            api_key=azure_key,
            openai_api_version=azure_version,
        )
        dataset = EvaluationDataset.from_list(samples)  # type: ignore[possibly-undefined]
        result = evaluate(  # type: ignore[possibly-undefined]
            dataset,
            metrics=[faithfulness, answer_relevancy, context_recall, context_precision],  # type: ignore[possibly-undefined]
            llm=ragas_llm,
            embeddings=ragas_embeddings,
        )
        df = result.to_pandas()
        metric_cols = ["faithfulness", "answer_relevancy", "context_recall", "context_precision"]

        per_query = [
            {col: float(df.iloc[i][col]) for col in metric_cols if col in df.columns}
            for i in range(len(df))
        ]
        avg = {col: round(float(df[col].mean()), 4) for col in metric_cols if col in df.columns}
        log.info("ragas.done", **avg)
        return per_query, avg

    except Exception as exc:
        log.warning("ragas.failed", error=str(exc))
        return [], {}


# ---------------------------------------------------------------------------
# DB helpers (full pipeline only)
# ---------------------------------------------------------------------------

async def _create_eval_run(conn, run_id: uuid.UUID, n: int) -> None:
    await conn.execute(
        sa_text(
            "INSERT INTO eval_runs (id, run_at, golden_set_size, metrics) "
            "VALUES (:id, now(), :size, '{}'::jsonb)"
        ),
        {"id": str(run_id), "size": n},
    )
    await conn.commit()


async def _insert_eval_result(
    conn, result_id: uuid.UUID, run_id: uuid.UUID, entry: dict,
    rewritten_query: str, chunks: list[dict], answer: str,
) -> None:
    await conn.execute(
        sa_text(
            "INSERT INTO eval_results "
            "(id, run_id, query_id, query, rewritten_query, retrieved_chunks, "
            "generated_answer, reference_answer, reference_issue_number, scores) "
            "VALUES (:id, :run_id, :qid, :query, :rewritten, CAST(:chunks AS jsonb), "
            ":answer, :ref_answer, :ref_num, '{}'::jsonb)"
        ),
        {
            "id": str(result_id),
            "run_id": str(run_id),
            "qid": entry["id"],
            "query": entry["query"],
            "rewritten": rewritten_query,
            "chunks": json.dumps([{"content": c["content"], "score": c.get("score", 0.0)} for c in chunks]),
            "answer": answer,
            "ref_answer": entry.get("reference_answer"),
            "ref_num": entry.get("reference_issue_number"),
        },
    )
    await conn.commit()


async def _update_result_scores(conn, result_id: str, scores: dict) -> None:
    await conn.execute(
        sa_text("UPDATE eval_results SET scores = CAST(:scores AS jsonb) WHERE id = :id"),
        {"scores": json.dumps(scores), "id": result_id},
    )


async def _update_run_metrics(conn, run_id: uuid.UUID, metrics: dict) -> None:
    await conn.execute(
        sa_text("UPDATE eval_runs SET metrics = CAST(:metrics AS jsonb) WHERE id = :id"),
        {"metrics": json.dumps(metrics), "id": str(run_id)},
    )
    await conn.commit()


async def _read_eval_results(conn, run_id: uuid.UUID) -> list[dict]:
    rows = await conn.execute(
        sa_text(
            "SELECT id, query_id FROM eval_results WHERE run_id = :run_id ORDER BY query_id"
        ),
        {"run_id": str(run_id)},
    )
    return [{"id": str(r[0]), "query_id": r[1]} for r in rows.fetchall()]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    from dotenv import load_dotenv  # type: ignore[import-untyped]
    load_dotenv()

    if not GOLDEN_PATH.exists():
        log.error("eval.golden_missing", path=str(GOLDEN_PATH))
        sys.exit(1)

    thresholds = yaml.safe_load(THRESHOLDS_PATH.read_text()).get("rag", {})
    golden = [json.loads(line) for line in GOLDEN_PATH.read_text().splitlines() if line.strip()]
    log.info("eval.loaded", golden=len(golden))
    n = len(golden)

    vault_addr = os.environ.get("LOCAL_VAULT_ADDR", "http://localhost:8200")
    vault_token = os.environ.get("VAULT_TOKEN", "dev-root-token")
    db_host = os.environ.get("DB_HOST", "localhost")
    model_server_url = os.environ.get("MODEL_SERVER_URL", "http://localhost:8001")

    secrets = await _fetch_vault_secrets(vault_addr, vault_token)
    raw_database_url = secrets.get("database_url", "")
    if not raw_database_url:
        log.error("vault.missing_key", key="database_url")
        sys.exit(1)
    database_url = raw_database_url.replace("@db:", f"@{db_host}:")

    azure_endpoint = secrets.get("azure_openai_endpoint", "")
    azure_key = secrets.get("azure_openai_api_key", "")
    azure_version = secrets.get("azure_openai_api_version", "2024-02-01")
    azure_embedding = secrets.get("azure_openai_embedding_deployment", "text-embedding-3-small")
    azure_chat = secrets.get("azure_openai_chat_deployment", "")
    azure_judge = secrets.get("azure_openai_judge_deployment", "gpt-4o")

    base = azure_endpoint.rstrip("/") if azure_endpoint else ""
    embed_url = f"{base}/openai/deployments/{azure_embedding}/embeddings?api-version={azure_version}" if base else ""
    chat_url = f"{base}/openai/deployments/{azure_chat}/chat/completions?api-version={azure_version}" if base and azure_chat else ""

    engine = create_async_engine(database_url, pool_pre_ping=True)
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5001"))
    mlflow.set_experiment("rag-pipeline-comparison")

    EVAL_DATASETS_DIR.mkdir(exist_ok=True)
    EVAL_RESULTS_DIR.mkdir(exist_ok=True)

    timestamp = int(time.time())
    run_id = uuid.uuid4()  # DB run for full pipeline

    all_avg_metrics: dict[str, dict] = {}

    with mlflow.start_run(run_name=f"rag-eval-{timestamp}"):
        mlflow.log_param("golden_set_size", n)
        mlflow.log_param("alpha", ALPHA)
        mlflow.log_param("top_k", TOP_K)
        mlflow.log_param("reranker_candidates", RERANKER_CANDIDATES)
        mlflow.log_param("eval_run_id", str(run_id))

        async with engine.connect() as conn:
            await _create_eval_run(conn, run_id, n)
            log.info("eval.db_run_created", run_id=str(run_id))

            async with httpx.AsyncClient(timeout=30) as http:

                for pipeline in PIPELINE_NAMES:
                    log.info("eval.pipeline_start", pipeline=pipeline)

                    dataset_rows: list[dict] = []
                    db_result_ids: list[str] = []  # only populated for full pipeline

                    for entry in golden:
                        query = entry["query"]
                        query_id = entry["id"]

                        # Embed once per query
                        if not embed_url or not azure_key:
                            log.warning("eval.embed_skipped", reason="azure_not_configured")
                            break
                        try:
                            embedding = await embed(http, query, embed_url, azure_key)
                        except httpx.HTTPError as exc:
                            log.warning("eval.embed_failed", query_id=query_id, error=str(exc))
                            continue

                        # Run the pipeline
                        if pipeline == "naive":
                            chunks, rewritten, label, entities = await run_naive(conn, embedding, TOP_K)
                        elif pipeline == "hybrid":
                            chunks, rewritten, label, entities = await run_hybrid(conn, query, embedding, TOP_K)
                        elif pipeline == "hybrid_rewrite":
                            chunks, rewritten, label, entities = await run_hybrid_rewrite(
                                conn, http, query, embedding, TOP_K, chat_url, azure_key, embed_url
                            )
                        else:  # hybrid_rewrite_rerank
                            chunks, rewritten, label, entities = await run_full_pipeline(
                                conn, http, query, embedding, TOP_K, chat_url, azure_key, embed_url, model_server_url
                            )

                        # Generate answer for all pipelines
                        answer = await _generate_answer(
                            http, query, [c["content"] for c in chunks], chat_url, azure_key
                        )

                        row = {
                            "query_id": query_id,
                            "query": query,
                            "rewritten_query": rewritten if rewritten != query else None,
                            "label": label,
                            "entities": entities,
                            "retrieved_chunks": [
                                {"content": c["content"], "score": c.get("score", 0.0)}
                                for c in chunks
                            ],
                            "generated_answer": answer,
                            "reference_answer": entry.get("reference_answer"),
                            "reference_issue_number": entry.get("reference_issue_number"),
                        }
                        dataset_rows.append(row)

                        # For full pipeline: also write to DB
                        if pipeline == "hybrid_rewrite_rerank":
                            result_id = uuid.uuid4()
                            await _insert_eval_result(
                                conn, result_id, run_id, entry,
                                rewritten, chunks, answer,
                            )
                            db_result_ids.append(str(result_id))
                            log.info("eval.db_result_saved", query_id=query_id)

                    # Write eval dataset file
                    dataset_path = EVAL_DATASETS_DIR / f"{pipeline}.jsonl"
                    dataset_path.write_text(
                        "\n".join(json.dumps(row) for row in dataset_rows)
                    )
                    log.info("eval.dataset_saved", pipeline=pipeline, path=str(dataset_path), rows=len(dataset_rows))

                    # Build RAGAS samples — grounded queries only (reference_answer present)
                    grounded_rows = [r for r in dataset_rows if r["reference_answer"]]
                    off_topic_rows = [r for r in dataset_rows if not r["reference_answer"]]
                    false_positive_rate = (
                        sum(1 for r in off_topic_rows if r["retrieved_chunks"]) / len(off_topic_rows)
                        if off_topic_rows else 0.0
                    )

                    ragas_samples = [
                        {
                            "user_input": r["query"],
                            "response": r["generated_answer"],
                            "retrieved_contexts": [c["content"] for c in r["retrieved_chunks"]],
                            "reference": r["reference_answer"],
                        }
                        for r in grounded_rows
                    ]

                    log.info("ragas.start", pipeline=pipeline, grounded=len(ragas_samples))
                    per_query_scores, avg_scores = await run_ragas(
                        ragas_samples, azure_endpoint, azure_key,
                        azure_version, azure_judge, azure_embedding,
                    )

                    # Attach per-query scores back to grounded rows
                    per_query_with_meta = []
                    for i, row in enumerate(grounded_rows):
                        scores = per_query_scores[i] if i < len(per_query_scores) else {}
                        per_query_with_meta.append({
                            "query_id": row["query_id"],
                            "query": row["query"],
                            "scores": scores,
                        })

                    avg_with_extras = {
                        **avg_scores,
                        "false_positive_rate": round(false_positive_rate, 4),
                        "grounded_queries": len(grounded_rows),
                        "off_topic_queries": len(off_topic_rows),
                    }
                    all_avg_metrics[pipeline] = avg_with_extras

                    # Write eval results file
                    results_path = EVAL_RESULTS_DIR / f"{pipeline}.json"
                    results_path.write_text(json.dumps({
                        "pipeline": pipeline,
                        "timestamp": timestamp,
                        "avg": avg_with_extras,
                        "per_query": per_query_with_meta,
                    }, indent=2))
                    log.info("eval.results_saved", pipeline=pipeline, path=str(results_path))

                    mlflow.log_metrics(
                        {f"{pipeline}_{k}": v for k, v in avg_scores.items() if isinstance(v, float)},
                    )

                    # For full pipeline: write per-query scores and avg metrics back to DB
                    if pipeline == "hybrid_rewrite_rerank" and per_query_scores and db_result_ids:
                        db_rows = await _read_eval_results(conn, run_id)
                        for db_row, scores in zip(db_rows, per_query_scores):
                            await _update_result_scores(conn, db_row["id"], scores)
                        await conn.commit()
                        await _update_run_metrics(conn, run_id, avg_with_extras)
                        log.info("eval.db_scores_updated", run_id=str(run_id))

        # Print summary table
        print(f"\n=== RAG Pipeline Evaluation — {timestamp} ===")
        print(f"{'Pipeline':<30} {'faith':>8} {'relevancy':>10} {'recall':>8} {'precision':>10} {'fp_rate':>8}")
        print("-" * 80)
        for p in PIPELINE_NAMES:
            m = all_avg_metrics.get(p, {})
            print(
                f"{p:<30} "
                f"{m.get('faithfulness', 0):>8.4f} "
                f"{m.get('answer_relevancy', 0):>10.4f} "
                f"{m.get('context_recall', 0):>8.4f} "
                f"{m.get('context_precision', 0):>10.4f} "
                f"{m.get('false_positive_rate', 0):>8.4f}"
            )

        print(f"\nDB eval run ID: {run_id}")
        print(f"Eval datasets:  {EVAL_DATASETS_DIR}/")
        print(f"Eval results:   {EVAL_RESULTS_DIR}/")

        # CI gate on full pipeline
        full = all_avg_metrics.get("hybrid_rewrite_rerank", {})
        gate_checks = [
            ("faithfulness", thresholds.get("faithfulness_min", 0)),
            ("answer_relevancy", thresholds.get("answer_relevancy_min", 0)),
            ("context_recall", thresholds.get("context_recall_min", 0)),
            ("context_precision", thresholds.get("context_precision_min", 0)),
        ]
        failed = [
            f"{k}={full.get(k, 0):.4f} < {threshold}"
            for k, threshold in gate_checks
            if full.get(k, 0) < threshold
        ]
        if failed:
            print("\nFAILED CI thresholds (hybrid_rewrite_rerank):")
            for f in failed:
                print(f"  {f}")
            await engine.dispose()
            sys.exit(1)

        print("\nAll CI thresholds passed.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
