import pytest
from app.infra.config import Settings
from pydantic import ValidationError


def test_settings_reject_unknown_values() -> None:
    with pytest.raises(ValidationError):
        Settings(UNKNOWN_SETTING="nope")


def test_settings_include_required_secret_names() -> None:
    settings = Settings()
    assert "AZURE_OPENAI_API_KEY" in settings.required_secret_names
    assert "JWT_SIGNING_KEY" in settings.required_secret_names


def test_settings_accept_mlflow_environment_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    monkeypatch.setenv("MLFLOW_BACKEND_STORE_URI", "postgresql://postgres:postgres@db:5432/mlflow")
    monkeypatch.setenv("MLFLOW_ARTIFACT_BUCKET", "mlflow-artifacts")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "minioadmin")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "minioadmin")

    settings = Settings()

    assert settings.mlflow_tracking_uri == "http://localhost:5000"
    assert settings.mlflow_artifact_bucket == "mlflow-artifacts"
