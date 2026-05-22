from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncConnection

from app.domain.rag import RagQueryRequest, RagQueryResponse
from app.infra.dependencies import get_db_conn, get_rag_service
from app.services.rag_service import RagService

router = APIRouter()


@router.post("/query", response_model=RagQueryResponse)
async def rag_query(
    request: RagQueryRequest,
    rag: RagService = Depends(get_rag_service),
    conn: AsyncConnection = Depends(get_db_conn),
) -> RagQueryResponse:
    return await rag.retrieve(request, conn)


@router.post("/ingest", status_code=202)
async def rag_ingest() -> dict[str, str]:
    """Corpus ingestion is driven by scripts/ingest_rag_corpus.py, not this endpoint."""
    return {"status": "accepted", "detail": "run scripts/ingest_rag_corpus.py"}
