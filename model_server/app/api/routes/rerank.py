from fastapi import APIRouter, Depends

from app.domain.rerank import RerankRequest, RerankResponse
from app.infra.dependencies import get_reranker_service
from app.services.reranker import RerankerService

router = APIRouter()


@router.post("/rerank", response_model=RerankResponse)
async def rerank(
    request: RerankRequest,
    service: RerankerService = Depends(get_reranker_service),
) -> RerankResponse:
    return await service.rerank(request)
