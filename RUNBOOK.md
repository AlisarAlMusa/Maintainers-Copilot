# Runbook

## Boot Locally

```bash
cp .env.example .env
docker compose up --build
```

## MLflow Infra

```bash
docker compose up -d db postgres-init minio minio-init mlflow
```

Open:

- MLflow UI: `http://localhost:${MLFLOW_PORT:-5000}`
- MinIO console: `http://localhost:9001`

Run a tracking smoke test:

```bash
uv run python scripts/test_mlflow_logging.py
```

If port `5000` is already in use, set these in `.env`:

```bash
MLFLOW_PORT=5001
MLFLOW_TRACKING_URI=http://localhost:5001
```

## Migrations

```bash
docker compose run --rm migrate
```

## Dataset Fetch

```bash
uv run python scripts/fetch_pandas_issues.py --recent-limit 500 --target-per-class 500 --output data/raw/pandas_issues.jsonl
uv run python scripts/split_dataset.py --input data/raw/pandas_issues.jsonl --output-dir data/processed
```

## Health Checks

```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
curl http://localhost:8001/health
```

## Troubleshooting

- If the API refuses to boot, confirm Vault is reachable and required secrets are present.
- If migrations fail, inspect `db` logs and confirm the `DATABASE_URL` secret in Vault.
- If MLflow does not start, inspect `postgres-init`, `minio-init`, and `mlflow` logs.
- If model-server readiness fails, confirm model artifacts and model-card hashes are configured.
- If traces are missing, confirm the OTLP endpoint and open the Jaeger UI.
