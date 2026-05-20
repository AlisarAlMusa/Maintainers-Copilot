from pathlib import Path


def test_mlflow_services_are_in_compose_stack() -> None:
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")

    assert "postgres-init:" in compose
    assert "minio-init:" in compose
    assert "mlflow:" in compose
    assert "${MLFLOW_PORT:-5000}:5000" in compose
    assert "--serve-artifacts" in compose
    assert "s3://${MLFLOW_ARTIFACT_BUCKET:-mlflow-artifacts}" in compose


def test_mlflow_reuses_existing_persistent_stores() -> None:
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")

    assert "postgres-data:/var/lib/postgresql/data" in compose
    assert "minio-data:/data" in compose
    assert "condition: service_completed_successfully" in compose
