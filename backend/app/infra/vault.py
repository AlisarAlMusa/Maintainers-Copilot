import httpx

from app.infra.config import Settings


class VaultUnavailableError(RuntimeError):
    """Raised when Vault cannot be reached during startup or readiness checks."""


class VaultClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(
            base_url=settings.vault_addr,
            headers={"X-Vault-Token": settings.vault_token},
            timeout=settings.http_timeout_seconds,
        )

    async def ensure_available(self) -> None:
        try:
            response = await self._client.get("/v1/sys/health")
        except httpx.HTTPError as exc:
            raise VaultUnavailableError("Vault health endpoint is unreachable") from exc
        if response.status_code not in {200, 429, 472, 473, 501, 503}:
            raise VaultUnavailableError(f"Vault returned unexpected status {response.status_code}")

    async def aclose(self) -> None:
        await self._client.aclose()
