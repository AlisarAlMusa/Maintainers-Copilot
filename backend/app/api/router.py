from fastapi import APIRouter

from app.api.routes import health, placeholders, rag, tools

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(placeholders.router, prefix="/v1", tags=["placeholders"])
api_router.include_router(tools.router, prefix="/v1/tools", tags=["tools"])
api_router.include_router(rag.router, prefix="/v1/rag", tags=["rag"])
