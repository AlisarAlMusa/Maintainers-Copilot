from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator

import structlog
from fastapi import Depends
from fastapi_users import BaseUserManager, FastAPIUsers, UUIDIDMixin
from fastapi_users.authentication import AuthenticationBackend, BearerTransport, JWTStrategy
from fastapi_users.db import SQLAlchemyUserDatabase
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.auth import UserCreate, UserRead, UserUpdate
from app.infra.config import get_settings
from app.infra.models import UserModel
from app.infra.session import get_async_session

log = structlog.get_logger(__name__)

SECRET_FALLBACK = "change-me-use-vault"


async def get_user_db(
    session: AsyncSession = Depends(get_async_session),
) -> AsyncGenerator[SQLAlchemyUserDatabase, None]:  # type: ignore[type-arg]
    yield SQLAlchemyUserDatabase(session, UserModel)


class UserManager(UUIDIDMixin, BaseUserManager[UserModel, uuid.UUID]):  # type: ignore[type-arg]
    @property
    def reset_password_token_secret(self) -> str:
        return get_settings().jwt_signing_key or SECRET_FALLBACK

    @property
    def verification_token_secret(self) -> str:
        return get_settings().jwt_signing_key or SECRET_FALLBACK

    async def on_after_register(self, user: UserModel, request=None) -> None:
        log.info("user.registered", user_id=str(user.id), email=user.email)

    async def on_after_login(self, user: UserModel, request=None, response=None) -> None:
        log.info("user.login", user_id=str(user.id))


async def get_user_manager(
    user_db: SQLAlchemyUserDatabase = Depends(get_user_db),  # type: ignore[type-arg]
) -> AsyncGenerator[UserManager, None]:
    yield UserManager(user_db)


def _jwt_strategy() -> JWTStrategy:  # type: ignore[type-arg]
    secret = get_settings().jwt_signing_key or SECRET_FALLBACK
    return JWTStrategy(secret=secret, lifetime_seconds=3600 * 8)


bearer_transport = BearerTransport(tokenUrl="/v1/auth/jwt/login")

auth_backend = AuthenticationBackend(
    name="jwt",
    transport=bearer_transport,
    get_strategy=_jwt_strategy,  # type: ignore[arg-type]
)

fastapi_users_instance = FastAPIUsers[UserModel, uuid.UUID](
    get_user_manager,
    [auth_backend],
)

current_active_user = fastapi_users_instance.current_user(active=True)


def require_admin(user: UserModel = Depends(current_active_user)) -> UserModel:
    """Dependency that requires the user to have the 'admin' role."""
    if user.role != "admin":
        from app.domain.errors import PermissionDeniedError
        raise PermissionDeniedError("Admin role is required.")
    return user


__all__ = [
    "auth_backend",
    "fastapi_users_instance",
    "current_active_user",
    "require_admin",
    "UserRead",
    "UserCreate",
    "UserUpdate",
]
