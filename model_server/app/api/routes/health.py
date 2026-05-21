from fastapi import APIRouter, Depends

from app.domain.health import DependencyStatus, HealthResponse, ReadinessResponse
from app.infra.config import Settings
from app.infra.dependencies import get_settings

router = APIRouter()
SETTINGS_DEPENDENCY = Depends(get_settings)


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = SETTINGS_DEPENDENCY) -> HealthResponse:
    return HealthResponse(service=settings.service_name, status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def ready(settings: Settings = SETTINGS_DEPENDENCY) -> ReadinessResponse:
    return ReadinessResponse(
        service=settings.service_name,
        status="ok",
        dependencies=[
            DependencyStatus(
                name="classifier",
                status="configured" if settings.classifier_artifact_uri else "missing",
                detail=settings.classifier_artifact_uri or "CLASSIFIER_ARTIFACT_URI not set",
            ),
            DependencyStatus(name="ner", status="ok", detail="deterministic-code-ner-v1"),
            DependencyStatus(
                name="summarizer", status="ok", detail=settings.summarizer_artifact_uri
            ),
        ],
    )
