from fastapi import APIRouter

from app.api.routes import auth, chat, health, memory, rag, tools, widgets

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/v1/auth", tags=["auth"])
api_router.include_router(tools.router, prefix="/v1/tools", tags=["tools"])
api_router.include_router(rag.router, prefix="/v1/rag", tags=["rag"])
api_router.include_router(chat.router, prefix="/v1/chat", tags=["chat"])
api_router.include_router(memory.router, prefix="/v1/memory", tags=["memory"])
api_router.include_router(widgets.admin_router, prefix="/v1/admin/widgets", tags=["admin-widgets"])
api_router.include_router(widgets.public_router, prefix="/v1/widgets", tags=["widgets"])
