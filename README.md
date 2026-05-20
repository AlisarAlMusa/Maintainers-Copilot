# Maintainer's Copilot

Week 7 solo project for the AIE Bootcamp. The system follows the project brief: a fine-tuned issue classifier, advanced RAG, authenticated chatbot with memory, and an embeddable React widget.

## Docs

- [PLAN.md](PLAN.md) - schedule, Monday checklist, and acceptance criteria.
- [ARCH.md](ARCH.md) - architecture, layers, services, and data flow.
- [DECISIONS.md](DECISIONS.md) - decisions that must be defended with numbers.
- [SECURITY.md](SECURITY.md) - auth, Vault, redaction, and origin allowlisting.
- [EVALS.md](EVALS.md) - golden sets, metrics, and CI gates.
- [RUNBOOK.md](RUNBOOK.md) - local boot, migrations, dataset fetch, and troubleshooting.
- [docs/COLAB_MLFLOW_SETUP.md](docs/COLAB_MLFLOW_SETUP.md) - Colab to MLflow tracking setup.

## Local Start

```bash
cp .env.example .env
docker compose up --build
```

The Monday foundation exposes:

- API health: `http://localhost:8000/health`
- API readiness: `http://localhost:8000/ready`
- Model server health: `http://localhost:8001/health`
- MLflow UI: `http://localhost:${MLFLOW_PORT:-5000}`
- Jaeger UI: `http://localhost:16686`
- MinIO console: `http://localhost:9001`
- Vault: `http://localhost:8200`

Secrets are resolved from Vault at service startup. `.env` is only for local bootstrap values and ports.

## MLflow Infra

```bash
docker compose up -d db postgres-init minio minio-init mlflow
uv run python scripts/test_mlflow_logging.py
```

The MLflow server stores metadata in the `mlflow` Postgres database and artifacts in the
`mlflow-artifacts` MinIO bucket.

If local port `5000` is already in use, set `MLFLOW_PORT=5001` in `.env` and use
`MLFLOW_TRACKING_URI=http://localhost:5001`.
