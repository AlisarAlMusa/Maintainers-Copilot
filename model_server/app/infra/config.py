from functools import lru_cache
from typing import ClassVar, cast

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )

    override: ClassVar["Settings | None"] = None

    # ── Non-secret config (read from .env) ────────────────────────────────────
    service_name: str = "model-server"
    app_env: str = "local"
    strict_boot: bool = False
    model_server_port: int = 8001
    jaeger_port: int = 16686
    minio_port: int = 9000

    vault_addr: str = "http://vault:8200"
    vault_token: str = Field(default="dev-root-token", repr=False)

    minio_endpoint: str = "minio:9000"
    mlflow_tracking_uri: str = "http://localhost:5001"
    mlflow_s3_endpoint_url: str = "http://minio:9000"
    mlflow_artifact_bucket: str = "mlflow-artifacts"

    model_server_url: str = "http://model-server:8001"
    otlp_endpoint: str = "http://jaeger:4317"

    classifier_artifact_uri: str = ""
    classifier_confidence_threshold: float = 0.70
    ner_artifact_uri: str = "models/ner/manifest.json"
    summarizer_artifact_uri: str = "models/summarizer/manifest.json"

    http_timeout_seconds: float = 10.0
    http_retry_attempts: int = 3

    # ── Secrets: populated from Vault at startup, never from a populated .env ─
    minio_access_key: str | None = Field(default=None, repr=False)
    minio_secret_key: str | None = Field(default=None, repr=False)
    jwt_signing_key: str | None = Field(default=None, repr=False)
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = Field(default=None, repr=False)
    azure_openai_api_version: str | None = None
    azure_openai_chat_deployment: str | None = None


@lru_cache
def get_settings() -> Settings:
    override = cast("Settings | None", getattr(get_settings, "override", None))
    if override is not None:
        return override
    return Settings()
