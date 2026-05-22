import pytest
from app.infra.config import Settings


def test_settings_ignore_unknown_env_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unknown env vars (docker-compose infra vars) are silently ignored."""
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret123")
    monkeypatch.setenv("MINIO_ROOT_PASSWORD", "secret456")
    settings = Settings()
    assert settings.vault_addr.startswith("http")


def test_secret_fields_empty_env_stays_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty .env entries (AZURE_OPENAI_API_KEY=) leave secret fields as None.
    env_ignore_empty=True is the enforced convention: real secrets only go in Vault."""
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "")
    monkeypatch.setenv("JWT_SIGNING_KEY", "")

    settings = Settings()

    assert settings.database_url is None
    assert settings.azure_openai_api_key is None
    assert settings.jwt_signing_key is None


def test_secret_fields_injectable_via_kwargs() -> None:
    """Tests inject secrets directly via kwargs — simulates Vault-hydrated Settings."""
    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@host:5432/db",
        jwt_signing_key="test-signing-key",
        azure_openai_api_key="test-key",
    )

    assert settings.database_url == "postgresql+asyncpg://user:pass@host:5432/db"
    assert settings.jwt_signing_key == "test-signing-key"
    assert settings.azure_openai_api_key == "test-key"


def test_non_secret_fields_populated_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-secret fields are read from .env as expected."""
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://mlflow:5001")
    monkeypatch.setenv("MLFLOW_ARTIFACT_BUCKET", "my-bucket")

    settings = Settings()

    assert settings.mlflow_tracking_uri == "http://mlflow:5001"
    assert settings.mlflow_artifact_bucket == "my-bucket"


def test_model_copy_injects_vault_secrets() -> None:
    """Simulates what lifespan does: vault_secrets merged into bootstrap Settings."""
    bootstrap = Settings()
    assert bootstrap.database_url is None

    hydrated = bootstrap.model_copy(update={
        "database_url": "postgresql+asyncpg://user:pass@db:5432/app",
        "jwt_signing_key": "vault-jwt-key",
        "azure_openai_api_key": "vault-azure-key",
    })

    assert hydrated.database_url == "postgresql+asyncpg://user:pass@db:5432/app"
    assert hydrated.jwt_signing_key == "vault-jwt-key"
    assert hydrated.azure_openai_api_key == "vault-azure-key"
    # Non-secret fields preserved
    assert hydrated.vault_addr == bootstrap.vault_addr
    assert hydrated.model_server_url == bootstrap.model_server_url
