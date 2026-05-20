from fastapi import APIRouter, Depends

from app.domain.health import DependencyStatus, HealthResponse, ReadinessResponse
from app.infra.config import Settings
from app.infra.dependencies import get_settings

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(service=settings.service_name, status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def ready(settings: Settings = Depends(get_settings)) -> ReadinessResponse:
    return ReadinessResponse(
        service=settings.service_name,
        status="ok",
        dependencies=[
            DependencyStatus(
                name="classifier", status="stub", detail=settings.classifier_artifact_uri
            ),
            DependencyStatus(name="ner", status="stub", detail=settings.ner_artifact_uri),
            DependencyStatus(
                name="summarizer", status="stub", detail=settings.summarizer_artifact_uri
            ),
        ],
    )
