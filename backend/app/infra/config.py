from functools import lru_cache
from typing import ClassVar, cast

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",       # .env has docker-compose infra vars not declared here
        env_ignore_empty=True,  # empty env values (AZURE_OPENAI_API_KEY=) stay None
    )

    override: ClassVar["Settings | None"] = None

    # ── Non-secret config (read from .env) ────────────────────────────────────
    service_name: str = "api"
    app_env: str = "local"
    strict_boot: bool = False
    api_port: int = 8000
    model_server_port: int = 8001
    streamlit_port: int = 8501
    widget_port: int = 8080
    host_port: int = 8081
    jaeger_port: int = 16686
    minio_port: int = 9000
    minio_console_port: int = 9001
    mlflow_port: int = 5001

    vault_addr: str = "http://vault:8200"
    vault_token: str = Field(default="dev-root-token", repr=False)

    minio_endpoint: str = "minio:9000"
    span_logs_bucket: str = "span-logs"
    mlflow_tracking_uri: str = "http://localhost:5001"
    mlflow_s3_endpoint_url: str = "http://minio:9000"
    mlflow_artifact_bucket: str = "mlflow-artifacts"

    model_server_url: str = "http://model-server:8001"
    otlp_endpoint: str = "http://jaeger:4317"

    http_timeout_seconds: float = 10.0
    http_retry_attempts: int = 3

    # RAG retrieval settings
    embedding_dimensions: int = 1536
    hybrid_alpha: float = 0.7
    reranker_top_n: int = 20
    retrieval_top_k: int = 5

    # Memory settings
    memory_ttl_seconds: int = 3600
    short_term_max_messages: int = 20

    # ── Secrets: populated from Vault at startup, never from a populated .env ─
    # .env keeps these as empty entries (e.g. AZURE_OPENAI_API_KEY=) so that
    # vault-init can read them if the developer fills them in locally.
    # env_ignore_empty=True ensures an empty entry leaves the field as None.
    # lifespan calls vault.fetch_app_secrets() and rebuilds Settings via
    # model_copy(update=vault_secrets) before any service is initialised.

    database_url: str | None = Field(default=None, repr=False)
    redis_url: str | None = Field(default=None, repr=False)
    minio_access_key: str | None = Field(default=None, repr=False)
    minio_secret_key: str | None = Field(default=None, repr=False)
    jwt_signing_key: str | None = Field(default=None, repr=False)
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = Field(default=None, repr=False)
    azure_openai_api_version: str | None = None
    azure_openai_chat_deployment: str | None = None
    azure_openai_embedding_deployment: str | None = None
    azure_openai_judge_deployment: str | None = None


@lru_cache
def get_settings() -> Settings:
    override = cast("Settings | None", getattr(get_settings, "override", None))
    if override is not None:
        return override
    return Settings()
