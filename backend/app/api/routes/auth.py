from fastapi import APIRouter

from app.domain.auth import UserCreate, UserRead, UserUpdate
from app.services.auth_service import auth_backend, fastapi_users_instance

router = APIRouter()

router.include_router(
    fastapi_users_instance.get_auth_router(auth_backend),
    prefix="/jwt",
    tags=["auth"],
)

router.include_router(
    fastapi_users_instance.get_register_router(UserRead, UserCreate),
    tags=["auth"],
)

router.include_router(
    fastapi_users_instance.get_users_router(UserRead, UserUpdate),
    prefix="/users",
    tags=["auth"],
)
