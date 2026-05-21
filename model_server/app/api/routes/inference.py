from fastapi import APIRouter, Depends, HTTPException, status

from app.domain.inference import (
    ClassificationRequest,
    ClassificationResponse,
    NerRequest,
    NerResponse,
    SummaryRequest,
    SummaryResponse,
)
from app.infra.dependencies import (
    get_classifier_service,
    get_ner_service,
    get_summarization_service,
)
from app.services.classifier import ClassifierService, ClassifierUnavailableError
from app.services.ner import NerService
from app.services.summarization import SummarizationService

router = APIRouter()
CLASSIFIER_SERVICE_DEPENDENCY = Depends(get_classifier_service)
NER_SERVICE_DEPENDENCY = Depends(get_ner_service)
SUMMARIZATION_SERVICE_DEPENDENCY = Depends(get_summarization_service)


@router.post("/classify", response_model=ClassificationResponse)
async def classify(
    request: ClassificationRequest,
    service: ClassifierService = CLASSIFIER_SERVICE_DEPENDENCY,
) -> ClassificationResponse:
    try:
        return await service.classify(request)
    except ClassifierUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/ner", response_model=NerResponse)
async def ner(
    request: NerRequest,
    service: NerService = NER_SERVICE_DEPENDENCY,
) -> NerResponse:
    return await service.extract_entities(request)


@router.post("/summarize", response_model=SummaryResponse)
async def summarize(
    request: SummaryRequest,
    service: SummarizationService = SUMMARIZATION_SERVICE_DEPENDENCY,
) -> SummaryResponse:
    return await service.summarize(request)
