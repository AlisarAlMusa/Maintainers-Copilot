from fastapi import APIRouter, Depends, Request

from app.domain.health import HealthResponse, ReadinessResponse
from app.infra.dependencies import get_settings
from app.infra.readiness import check_readiness
from app.infra.config import Settings

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(service=settings.service_name, status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def ready(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> ReadinessResponse:
    vault = getattr(request.app.state, "vault", None)
    redis = getattr(request.app.state, "redis", None)
    return await check_readiness(settings=settings, vault=vault, redis=redis)
