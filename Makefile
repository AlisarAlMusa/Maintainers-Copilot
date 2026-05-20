.PHONY: mlflow-infra mlflow-test

mlflow-infra:
	docker compose up -d db postgres-init minio minio-init mlflow

mlflow-test:
	uv run python scripts/test_mlflow_logging.py
