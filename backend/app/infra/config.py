from functools import lru_cache
from typing import ClassVar, cast

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    override: ClassVar["Settings | None"] = None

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
    mlflow_port: int = 5000

    vault_addr: str = "http://vault:8200"
    vault_token: str = Field(default="dev-root-token", repr=False)

    postgres_user: str = "postgres"
    postgres_password: str = Field(default="postgres", repr=False)
    postgres_db: str = "maintainers_copilot"
    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/maintainers_copilot"
    redis_url: str = "redis://redis:6379/0"

    minio_endpoint: str = "minio:9000"
    minio_root_user: str = "minioadmin"
    minio_root_password: str = Field(default="minioadmin", repr=False)
    minio_access_key: str | None = Field(default=None, repr=False)
    minio_secret_key: str | None = Field(default=None, repr=False)

    mlflow_db_name: str = "mlflow"
    mlflow_backend_store_uri: str = Field(
        default="postgresql://postgres:postgres@db:5432/mlflow",
        repr=False,
    )
    mlflow_tracking_uri: str = "http://localhost:5000"
    mlflow_s3_endpoint_url: str = "http://minio:9000"
    mlflow_artifact_bucket: str = "mlflow-artifacts"
    mlflow_server_allowed_hosts: str = "localhost:*,127.0.0.1:*"
    mlflow_server_cors_allowed_origins: str = "http://localhost:*"
    aws_access_key_id: str | None = Field(default=None, repr=False)
    aws_secret_access_key: str | None = Field(default=None, repr=False)

    model_server_url: str = "http://model-server:8001"
    otlp_endpoint: str = "http://jaeger:4317"
    jwt_signing_key: str | None = Field(default=None, repr=False)

    azure_openai_endpoint: str | None = None
    azure_openai_api_version: str | None = None
    azure_openai_chat_deployment: str | None = None
    azure_openai_embedding_deployment: str | None = None
    azure_openai_judge_deployment: str | None = None

    http_timeout_seconds: float = 10.0
    http_retry_attempts: int = 3

    @property
    def required_secret_names(self) -> tuple[str, ...]:
        return (
            "DATABASE_URL",
            "REDIS_URL",
            "MINIO_ACCESS_KEY",
            "MINIO_SECRET_KEY",
            "JWT_SIGNING_KEY",
            "AZURE_OPENAI_API_KEY",
        )


@lru_cache
def get_settings() -> Settings:
    override = cast("Settings | None", getattr(get_settings, "override", None))
    if override is not None:
        return override
    return Settings()
