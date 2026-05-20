from fastapi import APIRouter

from app.domain.common import PlaceholderResponse

router = APIRouter()


@router.get("/auth/status", response_model=PlaceholderResponse)
async def auth_status() -> PlaceholderResponse:
    return PlaceholderResponse(component="auth", status="planned")


@router.get("/chat/status", response_model=PlaceholderResponse)
async def chat_status() -> PlaceholderResponse:
    return PlaceholderResponse(component="chat", status="planned")


@router.get("/widgets/status", response_model=PlaceholderResponse)
async def widget_status() -> PlaceholderResponse:
    return PlaceholderResponse(component="widgets", status="planned")
