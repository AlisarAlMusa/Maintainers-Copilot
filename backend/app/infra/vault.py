from typing import Any

import httpx
import structlog

from app.infra.config import Settings

log = structlog.get_logger(__name__)


class VaultUnavailableError(RuntimeError):
    """Raised when Vault cannot be reached during startup."""


class VaultSecretNotFoundError(RuntimeError):
    """Raised when a required secret path does not exist in Vault."""


class VaultClient:
    # KV v2 paths relative to the 'secret/' mount
    _SECRET_PATHS = (
        "maintainers-copilot/db",
        "maintainers-copilot/redis",
        "maintainers-copilot/minio",
        "maintainers-copilot/jwt",
        "maintainers-copilot/azure-openai",
    )

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(
            base_url=settings.vault_addr,
            headers={"X-Vault-Token": settings.vault_token},
            timeout=settings.http_timeout_seconds,
        )

    async def ensure_available(self) -> None:
        """Check Vault health. Raises VaultUnavailableError if unreachable or unhealthy."""
        try:
            response = await self._client.get("/v1/sys/health")
        except httpx.HTTPError as exc:
            raise VaultUnavailableError("Vault health endpoint is unreachable") from exc
        # 200 = active+unsealed, 429 = standby, 47x = DR/perf standby, 501/503 = sealed/uninit
        if response.status_code not in {200, 429, 472, 473, 501, 503}:
            raise VaultUnavailableError(f"Vault returned unexpected status {response.status_code}")

    async def read_secret(self, path: str) -> dict[str, Any]:
        """Read one KV v2 secret. Returns the data dict. Raises on 404 or HTTP error."""
        try:
            response = await self._client.get(f"/v1/secret/data/{path}")
        except httpx.HTTPError as exc:
            raise VaultUnavailableError(f"Failed to read secret at secret/data/{path}") from exc
        if response.status_code == 404:
            raise VaultSecretNotFoundError(f"Secret not found: secret/data/{path}")
        response.raise_for_status()
        return response.json()["data"]["data"]

    async def fetch_app_secrets(self) -> dict[str, Any]:
        """
        Read all application secret paths and merge them into a flat dict whose keys
        match Settings field names. Missing paths are logged as warnings, not errors.
        """
        merged: dict[str, Any] = {}
        for path in self._SECRET_PATHS:
            try:
                data = await self.read_secret(path)
                merged.update(data)
                log.info("vault.secret.loaded", path=path, keys=list(data.keys()))
            except VaultSecretNotFoundError:
                log.warning("vault.secret.missing", path=path)
        return merged

    async def aclose(self) -> None:
        await self._client.aclose()
