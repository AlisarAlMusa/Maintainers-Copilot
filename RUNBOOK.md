# RUNBOOK — Maintainer's Copilot

Operational reference for running, debugging, and maintaining the stack.

---

## What Docker Runs Automatically

`docker compose up --build` starts everything below in dependency order.
You do not touch any of these manually during normal operation.

| Service | What it does |
|---|---|
| `vault` | HashiCorp Vault dev server — holds all app secrets |
| `vault-init` | Seeds secrets from `.env` into Vault on every start |
| `db` | PostgreSQL 16 + pgvector — primary data store |
| `postgres-init` | Creates the `mlflow` database inside `db` |
| `redis` | Short-term memory / session cache |
| `minio` | Object storage — eval reports, model artifacts, RAG snapshots |
| `minio-init` | Creates the `mlflow-artifacts` bucket in MinIO |
| `mlflow` | MLflow tracking server backed by Postgres + MinIO |
| `migrate` | Runs `alembic upgrade head` — applies all DB migrations |
| `api` | FastAPI backend — auth, chat, RAG, memory, widgets |
| `model-server` | ML inference — classifier, NER, summarizer, reranker |
| `chatbot` | Streamlit internal dashboard |
| `widget` | React embeddable chat widget |
| `host` | nginx demo host that embeds the widget |
| `jaeger` | Distributed tracing UI |

> `vault-init` reads `VAULT_SECRET_*` values from `.env` and writes them into
> Vault at startup. If you change a secret in `.env`, restart the stack so
> `vault-init` re-seeds Vault: `docker compose down && docker compose up --build`.

---

## First-Time Setup

Run once on a fresh clone. After this, `docker compose up --build` is enough.

### 1. Create your `.env`

```bash
cp .env.example .env
```

Fill in the `VAULT_SECRET_*` values in `.env` — these are the only values
you must provide. Everything else has working defaults for local dev.

Required secrets:

```bash
VAULT_SECRET_GITHUB_TOKEN=ghp_your_personal_access_token
VAULT_SECRET_AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
VAULT_SECRET_AZURE_OPENAI_API_KEY=your-api-key
VAULT_SECRET_AZURE_OPENAI_API_VERSION=2024-02-01
VAULT_SECRET_AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-4o
VAULT_SECRET_AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-small
VAULT_SECRET_AZURE_OPENAI_JUDGE_DEPLOYMENT=gpt-4o
VAULT_SECRET_JWT_SIGNING_KEY=<random strong secret>
```

Non-secret config for host-side scripts (already in `.env.example`):

```bash
LOCAL_VAULT_ADDR=http://localhost:8200   # scripts reach Vault through its published port
VAULT_TOKEN=dev-root-token               # same token used by containers
DB_HOST=localhost                        # scripts reach DB through its published port
```

### 2. Start the stack

```bash
docker compose up --build
```

Wait until all services are healthy. The API will not start until Vault,
the DB, migrations, Redis, MinIO, and the model-server are all ready.

### 3. Install host-side script dependencies

```bash
uv sync --group scripts
```

These packages (ragas, mlflow, langchain-openai, etc.) are used only by
scripts that run on your machine. They are never installed inside Docker images.

---

## Services and Ports

| Service | URL |
|---|---|
| API (FastAPI) | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Model server | http://localhost:8001 |
| Model server docs | http://localhost:8001/docs |
| Streamlit dashboard | http://localhost:8501 |
| Widget | http://localhost:8080 |
| Demo host (widget embed) | http://localhost:8081 |
| MLflow UI | http://localhost:5001 |
| MinIO console | http://localhost:9001 |
| Jaeger tracing UI | http://localhost:16686 |
| Vault UI | http://localhost:8200/ui |

---

## Scripts That Must Be Run by Hand

These are one-off data pipelines that run on your machine and connect to the
Dockerized services via their published ports. Docker does not run them.

### RAG Corpus Pipeline

Run in this order. The stack must be up before running either script.

**Step 1 — Fetch resolved pandas issues with maintainer answers**

```bash
python -m scripts.fetch_pandas_issues
```

- Talks to the GitHub API
- Fetches closed issues that have a maintainer (OWNER/MEMBER/COLLABORATOR) reply
- Each saved issue has: title, body, maintainer\_answer, resolution
- Output: `data/raw/rag_issues.jsonl`
- Default target: 800 issues with maintainer answers (`--target 800` to change)
- GitHub token comes from Vault (via `LOCAL_VAULT_ADDR`) — without it you get 60 req/hr

**Step 2 — Ingest corpus into pgvector**

```bash
python -m scripts.ingest_rag_corpus
```

- Reads `data/raw/rag_issues.jsonl` (produced by step 1)
- Reads `data/raw/pandas_mapped_issues.jsonl` (classifier training set) to exclude
  those issue numbers from the RAG corpus — leakage prevention
- Fetches pandas markdown docs from GitHub (live, capped at 80 files)
- Chunks each issue into up to 3 chunks: `issue_body`, `maintainer_answer`, `resolution`
- Embeds every chunk via Azure OpenAI `text-embedding-3-small`
- Stores documents + chunks + embeddings in Postgres (pgvector)
- Logs an MLflow run under experiment `rag-corpus-ingestion`

> **Leakage note:** `pandas_mapped_issues.jsonl` is the exact file used for
> classifier training — its issue numbers are excluded from the RAG corpus.
> If you re-fetch issues, re-ingest to keep the corpus clean.

### Build Golden Set References

Run once after `ingest_rag_corpus` completes. Fills `reference_issue_number` and
`reference_answer` in `data/golden/rag_golden.jsonl` by embedding each query and
finding the best matching chunk in the DB.

```bash
python -m scripts.build_golden_refs
```

- Skips entries that already have a reference (idempotent).
- Use `--overwrite` to refresh all entries.
- Use `--min-similarity 0.75` (default) to flag low-confidence matches.
- Low-confidence entries are written with `reference_low_confidence: true` for manual review.

---

### RAG Evaluation (4-Pipeline Comparison)

Requires the corpus to be ingested first.

```bash
python scripts/run_rag_eval.py
```

Compares four retrieval pipelines against `data/golden/rag_golden.jsonl` (25 queries):

| Pipeline | Description |
|---|---|
| `naive` | Dense-only, no rewrite, no rerank |
| `hybrid` | Dense + sparse fusion |
| `hybrid_rewrite` | Hybrid + entity-augmented query rewrite |
| `hybrid_rewrite_rerank` | Full pipeline — CI gate is applied here |

Metrics:
- `hit@5` and `MRR@10` — all 4 pipelines (keyword matching, fast)
- `faithfulness` and `answer_relevancy` — full pipeline only via RAGAS + Azure OpenAI judge

Results are printed to terminal and logged to MLflow under `rag-pipeline-comparison`.
Exits non-zero if the full pipeline fails CI thresholds in `eval_thresholds.yaml`.

### Embedding Model Comparison

```bash
python scripts/compare_embeddings.py
```

Compares `text-embedding-3-small` vs `text-embedding-ada-002` on the golden set.
Results logged to MLflow under `rag-embedding-comparison`.
Run before committing to an embedding model. Fill in results in `DECISIONS.md`.

### MLflow Smoke Test

```bash
python scripts/test_mlflow_logging.py
```

Verifies that MLflow can write to Postgres and read/write artifacts to MinIO.

---

## Health Checks

```bash
curl http://localhost:8000/health    # API alive
curl http://localhost:8000/ready     # API + all dependencies ready
curl http://localhost:8001/health    # model-server alive
curl http://localhost:8001/ready     # model-server + classifier loaded
```

---

## Database Migrations

Migrations run automatically via the `migrate` Docker service on every
`docker compose up`. To run manually (e.g. after writing a new migration):

```bash
docker compose run --rm migrate
```

---

## Vault — Inspecting and Patching Secrets

```bash
# See what is stored in Vault
docker exec <vault-container-id> vault kv get secret/maintainers-copilot/db
docker exec <vault-container-id> vault kv get secret/maintainers-copilot/azure-openai
docker exec <vault-container-id> vault kv get secret/maintainers-copilot/github

# Patch a single secret without restarting the whole stack
docker exec <vault-container-id> vault kv patch \
  secret/maintainers-copilot/azure-openai \
  azure_openai_api_key=new-key
```

The API and model-server read secrets once at startup. To pick up a patched
secret, restart only those services:

```bash
docker compose restart api model-server
```

---

## Troubleshooting

**API refuses to boot**
Check that Vault is healthy (`curl http://localhost:8200/v1/sys/health`) and
`vault-init` completed successfully (`docker compose logs vault-init`).

**Migrations fail**
Inspect `docker compose logs migrate` and `docker compose logs db`.
Confirm `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` are set in `.env`.

**MLflow does not start**
Check `docker compose logs postgres-init` — the `mlflow` DB must be created first.
Check `docker compose logs minio-init` — the artifact bucket must exist.

**Model-server readiness fails**
`CLASSIFIER_ARTIFACT_URI` must point to a valid local path or MLflow artifact URI.
If it is empty, `/ready` returns 503 — this is intentional.

**RAG ingest fails with "vault.unreachable"**
Confirm Docker is running and `LOCAL_VAULT_ADDR=http://localhost:8200` is set in `.env`.
Vault listens on port 8200 — check `docker compose ps vault`.

**RAG ingest fails with "ingest.missing_issues_file"**
Run `python -m scripts.fetch_pandas_issues` first.

**GitHub rate limit during fetch**
Confirm `VAULT_SECRET_GITHUB_TOKEN` is set in `.env` and Docker was restarted
so `vault-init` seeded the new token into Vault.

**Traces missing in Jaeger**
Confirm `OTLP_ENDPOINT=http://jaeger:4317` is set and Jaeger is healthy.
Open http://localhost:16686 and search by service name.
