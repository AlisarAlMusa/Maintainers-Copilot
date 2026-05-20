from app.infra.config import Settings, get_settings as cached_settings


async def get_settings() -> Settings:
    return cached_settings()
