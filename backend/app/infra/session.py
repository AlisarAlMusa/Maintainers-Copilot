from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.config import get_settings

_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_session_factory(database_url: str) -> None:
    """Create the async session factory. Called once from lifespan after Vault secrets load."""
    global _session_factory
    engine = create_async_engine(database_url, pool_pre_ping=True)
    _session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a scoped AsyncSession."""
    factory = _session_factory
    if factory is None:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError("database_url not configured")
        init_session_factory(settings.database_url)
        factory = _session_factory  # type: ignore[assignment]
    assert factory is not None
    async with factory() as session:
        yield session
