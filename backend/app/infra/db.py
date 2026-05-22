from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.infra.config import Settings

_engine: AsyncEngine | None = None


def init_engine(settings: Settings) -> AsyncEngine:
    global _engine
    _engine = create_async_engine(
        settings.database_url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )
    return _engine


def get_engine() -> AsyncEngine:
    if _engine is None:
        raise RuntimeError("Database engine not initialised — call init_engine() at lifespan")
    return _engine


async def dispose_engine() -> None:
    if _engine is not None:
        await _engine.dispose()


async def get_conn() -> AsyncConnection:
    """FastAPI dependency — yields an async connection, auto-commits on exit."""
    async with get_engine().connect() as conn:
        yield conn
        await conn.commit()
