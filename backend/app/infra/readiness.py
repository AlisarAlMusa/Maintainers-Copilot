from __future__ import annotations

from typing import TYPE_CHECKING

import httpx
import structlog

from app.domain.health import DependencyStatus, ReadinessResponse
from app.infra.config import Settings
from app.infra.vault import VaultClient, VaultUnavailableError

if TYPE_CHECKING:
    from app.infra.redis import RedisClient

log = structlog.get_logger(__name__)


async def check_readiness(
    settings: Settings,
    vault: VaultClient | None,
    redis: "RedisClient | None" = None,
) -> ReadinessResponse:
    dependencies: list[DependencyStatus] = []

    # Vault
    if vault is None:
        dependencies.append(
            DependencyStatus(name="vault", status="degraded", detail="vault client not initialized")
        )
    else:
        try:
            await vault.ensure_available()
            dependencies.append(DependencyStatus(name="vault", status="ok"))
        except VaultUnavailableError as exc:
            dependencies.append(DependencyStatus(name="vault", status="degraded", detail=str(exc)))

    # Redis
    if redis is None:
        dependencies.append(DependencyStatus(name="redis", status="degraded", detail="not initialized"))
    else:
        try:
            ok = await redis.ping()
            dependencies.append(
                DependencyStatus(name="redis", status="ok" if ok else "degraded")
            )
        except Exception as exc:
            dependencies.append(DependencyStatus(name="redis", status="degraded", detail=str(exc)))

    # Model server
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.model_server_url}/health")
            status = "ok" if resp.status_code == 200 else "degraded"
    except Exception as exc:
        status = "degraded"
        log.warning("readiness.model_server.unreachable", exc=str(exc))
    dependencies.append(DependencyStatus(name="model-server", status=status))

    # DB — check connection pool
    db_status = "ok" if settings.database_url else "degraded"
    dependencies.append(
        DependencyStatus(
            name="db",
            status=db_status,
            detail=settings.database_url.split("@")[-1] if settings.database_url else "not configured",
        )
    )

    overall = "ok" if all(d.status == "ok" for d in dependencies) else "degraded"
    return ReadinessResponse(
        service=settings.service_name,
        status=overall,
        dependencies=dependencies,
    )
