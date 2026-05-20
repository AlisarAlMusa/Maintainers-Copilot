from functools import lru_cache

from app.infra.config import Settings, get_settings as cached_settings
from app.services.inference import InferenceService


async def get_settings() -> Settings:
    return cached_settings()


@lru_cache
def build_inference_service() -> InferenceService:
    return InferenceService(settings=cached_settings())


async def get_inference_service() -> InferenceService:
    return build_inference_service()
