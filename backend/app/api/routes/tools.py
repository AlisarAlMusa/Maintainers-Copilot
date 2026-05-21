from fastapi import APIRouter, Depends, HTTPException, status

from app.domain.tools import (
    ToolClassifyRequest,
    ToolClassifyResponse,
    ToolNerRequest,
    ToolNerResponse,
    ToolSummaryRequest,
    ToolSummaryResponse,
)
from app.infra.dependencies import get_model_server_client
from app.services.model_server_client import ModelServerClient, ModelServerClientError

router = APIRouter()
MODEL_SERVER_CLIENT_DEPENDENCY = Depends(get_model_server_client)


@router.post("/classify", response_model=ToolClassifyResponse)
async def classify_issue(
    request: ToolClassifyRequest,
    client: ModelServerClient = MODEL_SERVER_CLIENT_DEPENDENCY,
) -> ToolClassifyResponse:
    try:
        return await client.classify(request)
    except ModelServerClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/ner", response_model=ToolNerResponse)
async def extract_entities(
    request: ToolNerRequest,
    client: ModelServerClient = MODEL_SERVER_CLIENT_DEPENDENCY,
) -> ToolNerResponse:
    try:
        return await client.extract_entities(request)
    except ModelServerClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/summarize", response_model=ToolSummaryResponse)
async def summarize(
    request: ToolSummaryRequest,
    client: ModelServerClient = MODEL_SERVER_CLIENT_DEPENDENCY,
) -> ToolSummaryResponse:
    try:
        return await client.summarize(request)
    except ModelServerClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
