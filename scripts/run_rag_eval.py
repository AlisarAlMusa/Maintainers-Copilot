"""RAG pipeline comparison — evaluates four variants on the golden set.

Variants:
  naive                 dense-only, no rewrite, no rerank
  hybrid                dense+sparse fusion, no rewrite, no rerank
  hybrid_rewrite        dense+sparse, entity-augmented rewrite, no rerank
  hybrid_rewrite_rerank full pipeline (CI gate applied here)

Metrics per variant:
  hit@5    — fraction of 25 queries where a keyword-matching chunk is in top-5
  MRR@10   — mean reciprocal rank

Full pipeline only (hybrid_rewrite_rerank):
  faithfulness        — RAGAS: is the answer grounded in the retrieved context?
  answer_relevancy    — RAGAS: does the answer address the question?

RAGAS uses langchain-openai with Azure OpenAI as the judge LLM and embeddings.
Falls back to a custom LLM judge if RAGAS is not installed.

MLflow layout:
  experiment: rag-pipeline-comparison
  parent run: rag-eval-<timestamp>
    └── child run: naive
    └── child run: hybrid
    └── child run: hybrid_rewrite
    └── child run: hybrid_rewrite_rerank   ← CI gate thresholds applied here

Artifacts written:
  eval_reports/rag_eval_report.json   (full table)
  eval_reports/rag_comparison.md      (human-readable table)

Run:
    python scripts/run_rag_eval.py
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
import yaml
from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import create_async_engine

try:
    from ragas import EvaluationDataset, evaluate
    from ragas.metrics import answer_relevancy, faithfulness

    RAGAS_AVAILABLE = True
except ImportError:
    RAGAS_AVAILABLE = False

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Vault secret fetch (scripts never read secrets from .env directly)
# ---------------------------------------------------------------------------

async def _fetch_vault_secrets(vault_addr: str, vault_token: str) -> dict[str, str]:
    """Fetch DB and Azure OpenAI secrets from Vault KV v2.

    Exits the process if Vault is unreachable — scripts cannot proceed
    without their credentials, unlike services that may have a grace period.
    """
    paths = [
        "maintainers-copilot/db",
        "maintainers-copilot/azure-openai",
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
        log.error("vault.unreachable", error=str(exc), hint="Is Docker running? VAULT_ADDR correct?")
        sys.exit(1)
    return secrets


GOLDEN_PATH = Path("data/golden/rag_golden.jsonl")
THRESHOLDS_PATH = Path("eval_thresholds.yaml")
REPORT_DIR = Path("eval_reports")
TOP_K = 5
RERANKER_CANDIDATES = 20
ALPHA = 0.7

JUDGE_SYSTEM = (
    "You are an evaluation judge. Score the answer strictly on the criterion given. "
    "Return only a JSON object {\"score\": <float 0.0–1.0>}."
)


# ---------------------------------------------------------------------------
# Retrieval helpers (direct SQL — no FastAPI stack needed)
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


async def _dense_and_sparse(conn, query: str, embedding: list[float], n: int) -> tuple[list[dict], list[dict]]:
    emb_str = "[" + ",".join(str(v) for v in embedding) + "]"
    dense_res = await conn.execute(
        sa_text(
            "SELECT id, content, 1-(embedding <=> :emb::vector) AS ds "
            "FROM chunks ORDER BY embedding <=> :emb::vector LIMIT :n"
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


async def _rewrite(
    client: httpx.AsyncClient, query: str, chat_url: str, api_key: str
) -> str:
    """Entity-augmented rewrite with no entities (eval context has no NER output)."""
    if not chat_url or not api_key:
        return query
    payload = {
        "messages": [
            {
                "role": "system",
                "content": "You rewrite search queries for technical documentation retrieval. Return only the rewritten query.",
            },
            {
                "role": "user",
                "content": f"Rewrite this query to be more specific and entity-rich:\n{query}",
            },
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
# Pipeline runners
# ---------------------------------------------------------------------------

async def run_naive(conn, embedding: list[float], top_k: int) -> list[dict]:
    emb_str = "[" + ",".join(str(v) for v in embedding) + "]"
    result = await conn.execute(
        sa_text("SELECT id, content FROM chunks ORDER BY embedding <=> :emb::vector LIMIT :k"),
        {"emb": emb_str, "k": top_k},
    )
    return [{"id": r[0], "content": r[1]} for r in result.fetchall()]


async def run_hybrid(conn, query: str, embedding: list[float], top_k: int) -> list[dict]:
    dense, sparse = await _dense_and_sparse(conn, query, embedding, top_k * 4)
    return _fuse(dense, sparse)[:top_k]


async def run_hybrid_rewrite(
    conn, client: httpx.AsyncClient, query: str, embedding: list[float],
    top_k: int, chat_url: str, api_key: str, embed_url: str
) -> tuple[list[dict], str]:
    rewritten = await _rewrite(client, query, chat_url, api_key)
    # Re-embed the rewritten query
    if rewritten != query and embed_url and api_key:
        try:
            rewritten_emb = await embed(client, rewritten, embed_url, api_key)
        except httpx.HTTPError:
            rewritten_emb = embedding
    else:
        rewritten_emb = embedding
    dense, sparse = await _dense_and_sparse(conn, rewritten, rewritten_emb, top_k * 4)
    return _fuse(dense, sparse)[:top_k], rewritten


async def run_hybrid_rewrite_rerank(
    conn, client: httpx.AsyncClient, query: str, embedding: list[float],
    top_k: int, chat_url: str, api_key: str, embed_url: str, model_server_url: str
) -> tuple[list[dict], str]:
    chunks, rewritten = await run_hybrid_rewrite(
        conn, client, query, embedding, RERANKER_CANDIDATES, chat_url, api_key, embed_url
    )
    reranked = await _rerank(rewritten, chunks, model_server_url)
    return reranked[:top_k], rewritten


# ---------------------------------------------------------------------------
# LLM judge
# ---------------------------------------------------------------------------

async def llm_judge_score(
    client: httpx.AsyncClient, criterion: str, query: str,
    context: str, judge_url: str, api_key: str,
) -> float:
    prompt = (
        f"Criterion: {criterion}\nQuery: {query}\nContext: {context[:1000]}\n\n"
        "Return JSON {\"score\": <float 0.0-1.0>}."
    )
    try:
        resp = await client.post(
            judge_url,
            json={
                "messages": [
                    {"role": "system", "content": JUDGE_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 32,
                "temperature": 0.0,
            },
            headers={"api-key": api_key},
        )
        resp.raise_for_status()
        return float(json.loads(resp.json()["choices"][0]["message"]["content"].strip())["score"])
    except Exception:
        return 0.5


# ---------------------------------------------------------------------------
# Answer generation (needed for RAGAS faithfulness / answer_relevancy)
# ---------------------------------------------------------------------------

async def _generate_answer(
    client: httpx.AsyncClient, query: str, contexts: list[str],
    chat_url: str, api_key: str,
) -> str:
    """Generate an answer from retrieved chunks. Used to populate RAGAS dataset."""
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
            {
                "role": "user",
                "content": f"Context:\n{context_text}\n\nQuestion: {query}",
            },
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
# Metric helpers
# ---------------------------------------------------------------------------

def hit_at_k(chunks: list[dict], keywords: list[str], k: int = 5) -> bool:
    return any(
        any(kw.lower() in c["content"].lower() for kw in keywords)
        for c in chunks[:k]
    )


def mrr(chunks: list[dict], keywords: list[str], k: int = 10) -> float:
    for i, c in enumerate(chunks[:k]):
        if any(kw.lower() in c["content"].lower() for kw in keywords):
            return 1.0 / (i + 1)
    return 0.0


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

PIPELINE_NAMES = ("naive", "hybrid", "hybrid_rewrite", "hybrid_rewrite_rerank")


async def main() -> None:
    from dotenv import load_dotenv  # type: ignore[import-untyped]
    load_dotenv()

    if not GOLDEN_PATH.exists():
        log.error("eval.golden_missing", path=str(GOLDEN_PATH))
        sys.exit(1)

    thresholds = yaml.safe_load(THRESHOLDS_PATH.read_text()).get("rag", {})
    golden = [json.loads(line) for line in GOLDEN_PATH.read_text().splitlines() if line.strip()]
    log.info("eval.loaded", golden=len(golden))

    # ── Non-secret config from .env ───────────────────────────────────────────
    # VAULT_ADDR and VAULT_TOKEN are not secrets — they are connection config.
    # Actual credentials (DB password, API keys) come exclusively from Vault.
    # LOCAL_VAULT_ADDR is distinct from VAULT_ADDR (http://vault:8200 — Docker-internal).
    # Scripts run on the host and reach Vault through its published port.
    vault_addr = os.environ.get("LOCAL_VAULT_ADDR", "http://localhost:8200")
    vault_token = os.environ.get("VAULT_TOKEN", "dev-root-token")
    # DB_HOST allows running the script from the host machine: Vault stores
    # the URL with Docker-internal hostname "db"; replace it with "localhost"
    # (or the value of DB_HOST) when the script is not running inside Docker.
    db_host = os.environ.get("DB_HOST", "localhost")
    model_server_url = os.environ.get("MODEL_SERVER_URL", "http://localhost:8001")

    # ── Secrets from Vault ────────────────────────────────────────────────────
    secrets = await _fetch_vault_secrets(vault_addr, vault_token)

    raw_database_url = secrets.get("database_url", "")
    if not raw_database_url:
        log.error("vault.missing_key", key="database_url", path="maintainers-copilot/db")
        sys.exit(1)
    # Replace the Docker-internal hostname so the script can reach the DB from the host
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
    judge_url = f"{base}/openai/deployments/{azure_judge}/chat/completions?api-version={azure_version}" if base else ""

    engine = create_async_engine(database_url, pool_pre_ping=True)
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5001"))
    mlflow.set_experiment("rag-pipeline-comparison")

    # Accumulators per pipeline
    hits: dict[str, int] = {p: 0 for p in PIPELINE_NAMES}
    rr_sum: dict[str, float] = {p: 0.0 for p in PIPELINE_NAMES}
    # RAGAS samples: collected on full pipeline only, evaluated after the golden loop
    ragas_samples: list[dict[str, object]] = []
    n = len(golden)

    timestamp = int(time.time())

    with mlflow.start_run(run_name=f"rag-eval-{timestamp}"):
        mlflow.log_param("golden_set_size", n)
        mlflow.log_param("alpha", ALPHA)
        mlflow.log_param("top_k", TOP_K)
        mlflow.log_param("reranker_candidates", RERANKER_CANDIDATES)

        async with httpx.AsyncClient(timeout=30) as http:
            async with engine.connect() as conn:
                for entry in golden:
                    query = entry["query"]
                    keywords = entry.get("tags", entry.get("expected_keywords", []))

                    # Embed the original query once (reused by naive and hybrid variants)
                    if embed_url and azure_key:
                        try:
                            embedding = await embed(http, query, embed_url, azure_key)
                        except httpx.HTTPError as exc:
                            log.warning("eval.embed_failed", query=query, error=str(exc))
                            continue
                    else:
                        log.warning("eval.embed_skipped", reason="azure_not_configured")
                        break

                    # ── naive ──────────────────────────────────────────────
                    with mlflow.start_run(run_name="naive", nested=True):
                        naive_chunks = await run_naive(conn, embedding, TOP_K)
                        if hit_at_k(naive_chunks, keywords):
                            hits["naive"] += 1
                        rr_sum["naive"] += mrr(naive_chunks, keywords)

                    # ── hybrid ─────────────────────────────────────────────
                    with mlflow.start_run(run_name="hybrid", nested=True):
                        hybrid_chunks = await run_hybrid(conn, query, embedding, TOP_K)
                        if hit_at_k(hybrid_chunks, keywords):
                            hits["hybrid"] += 1
                        rr_sum["hybrid"] += mrr(hybrid_chunks, keywords)

                    # ── hybrid_rewrite ─────────────────────────────────────
                    with mlflow.start_run(run_name="hybrid_rewrite", nested=True):
                        hr_chunks, _ = await run_hybrid_rewrite(
                            conn, http, query, embedding, TOP_K, chat_url, azure_key, embed_url
                        )
                        if hit_at_k(hr_chunks, keywords):
                            hits["hybrid_rewrite"] += 1
                        rr_sum["hybrid_rewrite"] += mrr(hr_chunks, keywords)

                    # ── hybrid_rewrite_rerank (full pipeline) ──────────────
                    with mlflow.start_run(run_name="hybrid_rewrite_rerank", nested=True):
                        hrr_chunks, _ = await run_hybrid_rewrite_rerank(
                            conn, http, query, embedding, TOP_K, chat_url, azure_key, embed_url, model_server_url
                        )
                        if hit_at_k(hrr_chunks, keywords):
                            hits["hybrid_rewrite_rerank"] += 1
                        rr_sum["hybrid_rewrite_rerank"] += mrr(hrr_chunks, keywords)

                        # Collect RAGAS sample: generate an answer from retrieved context
                        if hrr_chunks and azure_key and chat_url:
                            answer = await _generate_answer(
                                http, query,
                                [c["content"] for c in hrr_chunks],
                                chat_url, azure_key,
                            )
                            ragas_samples.append({
                                "user_input": query,
                                "response": answer,
                                "retrieved_contexts": [c["content"] for c in hrr_chunks],
                            })

        # ── Aggregate retrieval metrics (all 4 pipelines) ─────────────────
        metrics: dict[str, float] = {}
        for p in PIPELINE_NAMES:
            metrics[f"{p}_hit_at_5"] = hits[p] / n
            metrics[f"{p}_mrr_at_10"] = rr_sum[p] / n

        # ── RAGAS answer-quality metrics (full pipeline only) ─────────────
        ragas_faithfulness = 0.0
        ragas_answer_relevancy = 0.0
        ragas_source = "none"

        if ragas_samples and RAGAS_AVAILABLE and azure_key and azure_endpoint:
            log.info("ragas.evaluating", samples=len(ragas_samples))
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
                dataset = EvaluationDataset.from_list(ragas_samples)  # type: ignore[possibly-undefined]
                result = evaluate(  # type: ignore[possibly-undefined]
                    dataset,
                    metrics=[faithfulness, answer_relevancy],  # type: ignore[possibly-undefined]
                    llm=ragas_llm,
                    embeddings=ragas_embeddings,
                )
                df = result.to_pandas()
                ragas_faithfulness = float(df["faithfulness"].mean())
                ragas_answer_relevancy = float(df["answer_relevancy"].mean())
                ragas_source = "ragas"
                log.info(
                    "ragas.done",
                    faithfulness=ragas_faithfulness,
                    answer_relevancy=ragas_answer_relevancy,
                )
            except Exception as exc:
                log.warning("ragas.failed", error=str(exc), fallback="custom_judge")
                ragas_source = "custom_judge_fallback"

        if ragas_source != "ragas" and ragas_samples and azure_key and judge_url:
            # Fallback: custom LLM judge when RAGAS is unavailable or errored
            async with httpx.AsyncClient(timeout=30) as http_judge:
                faith_scores: list[float] = []
                relev_scores: list[float] = []
                for sample in ragas_samples:
                    ctx = "\n\n".join(str(c)[:300] for c in list(sample["retrieved_contexts"])[:3])  # type: ignore[arg-type]
                    faith_scores.append(await llm_judge_score(
                        http_judge, "faithfulness: does the context fully support the answer?",
                        str(sample["user_input"]), ctx, judge_url, azure_key,
                    ))
                    relev_scores.append(await llm_judge_score(
                        http_judge, "answer_relevancy: does the context address the query?",
                        str(sample["user_input"]), ctx, judge_url, azure_key,
                    ))
            ragas_faithfulness = sum(faith_scores) / len(faith_scores) if faith_scores else 0.0
            ragas_answer_relevancy = sum(relev_scores) / len(relev_scores) if relev_scores else 0.0
            ragas_source = "custom_judge_fallback"

        metrics["hybrid_rewrite_rerank_faithfulness"] = ragas_faithfulness
        metrics["hybrid_rewrite_rerank_answer_relevancy"] = ragas_answer_relevancy

        mlflow.log_param("answer_quality_source", ragas_source)
        mlflow.log_metrics(metrics)

        # ── Comparison table ──────────────────────────────────────────────
        header = f"{'Pipeline':<30} {'hit@5':>8} {'MRR@10':>8}"
        rows = [header, "-" * len(header)]
        for p in PIPELINE_NAMES:
            rows.append(
                f"{p:<30} {metrics[f'{p}_hit_at_5']:>8.4f} {metrics[f'{p}_mrr_at_10']:>8.4f}"
            )
        rows.append("")
        rows.append(
            f"{'hybrid_rewrite_rerank faithfulness':<30} {metrics['hybrid_rewrite_rerank_faithfulness']:>8.4f}"
            f"  [{ragas_source}]"
        )
        rows.append(
            f"{'hybrid_rewrite_rerank relevancy':<30} {metrics['hybrid_rewrite_rerank_answer_relevancy']:>8.4f}"
            f"  [{ragas_source}]"
        )
        table = "\n".join(rows)

        print("\n=== RAG Pipeline Comparison ===")
        print(table)

        REPORT_DIR.mkdir(exist_ok=True)
        report = {
            "metrics": metrics,
            "thresholds": thresholds,
            "golden_set_size": n,
            "timestamp": timestamp,
        }
        report_path = REPORT_DIR / "rag_eval_report.json"
        report_path.write_text(json.dumps(report, indent=2))

        md_path = REPORT_DIR / "rag_comparison.md"
        md_path.write_text(f"# RAG Pipeline Comparison\n\n```\n{table}\n```\n")
        mlflow.log_artifact(str(report_path), artifact_path="eval_reports")
        mlflow.log_artifact(str(md_path), artifact_path="eval_reports")

        # ── CI gate: full pipeline only ───────────────────────────────────
        gate_checks = [
            ("hybrid_rewrite_rerank_hit_at_5", thresholds.get("hit_at_5_min", 0)),
            ("hybrid_rewrite_rerank_mrr_at_10", thresholds.get("mrr_at_10_min", 0)),
            ("hybrid_rewrite_rerank_faithfulness", thresholds.get("faithfulness_min", 0)),
            ("hybrid_rewrite_rerank_answer_relevancy", thresholds.get("answer_relevancy_min", 0)),
        ]
        failed = [
            f"{k}={metrics[k]:.4f} < {threshold}"
            for k, threshold in gate_checks
            if metrics[k] < threshold
        ]
        if failed:
            print("\nFAILED thresholds (hybrid_rewrite_rerank):")
            for f in failed:
                print(f"  {f}")
            await engine.dispose()
            sys.exit(1)

        print("\nAll CI thresholds passed.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
