from app.domain.health import DependencyStatus, ReadinessResponse
from app.infra.config import Settings
from app.infra.vault import VaultClient, VaultUnavailableError


async def check_readiness(
    settings: Settings,
    vault: VaultClient | None,
) -> ReadinessResponse:
    dependencies: list[DependencyStatus] = []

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

    dependencies.extend(
        [
            DependencyStatus(name="db", status="planned", detail=settings.database_url.split("@")[-1]),
            DependencyStatus(name="redis", status="planned", detail=settings.redis_url),
            DependencyStatus(name="minio", status="planned", detail=settings.minio_endpoint),
            DependencyStatus(name="model-server", status="planned", detail=settings.model_server_url),
        ]
    )

    overall = "ok" if all(item.status == "ok" for item in dependencies[:1]) else "degraded"
    return ReadinessResponse(
        service=settings.service_name,
        status=overall,
        dependencies=dependencies,
    )
