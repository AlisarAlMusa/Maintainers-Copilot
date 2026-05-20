from fastapi import APIRouter, Depends

from app.domain.inference import (
    ClassificationRequest,
    ClassificationResponse,
    Entity,
    NerRequest,
    NerResponse,
    SummaryRequest,
    SummaryResponse,
)
from app.infra.dependencies import get_inference_service
from app.services.inference import InferenceService

router = APIRouter()


@router.post("/classify", response_model=ClassificationResponse)
async def classify(
    request: ClassificationRequest,
    service: InferenceService = Depends(get_inference_service),
) -> ClassificationResponse:
    return await service.classify(request)


@router.post("/ner", response_model=NerResponse)
async def ner(
    request: NerRequest,
    service: InferenceService = Depends(get_inference_service),
) -> NerResponse:
    return await service.extract_entities(request)


@router.post("/summarize", response_model=SummaryResponse)
async def summarize(
    request: SummaryRequest,
    service: InferenceService = Depends(get_inference_service),
) -> SummaryResponse:
    return await service.summarize(request)
