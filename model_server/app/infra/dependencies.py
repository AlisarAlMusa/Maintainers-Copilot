from functools import lru_cache

from app.infra.config import Settings
from app.infra.config import get_settings as cached_settings
from app.services.classifier import ClassifierService
from app.services.ner import NerService
from app.services.reranker import RerankerService
from app.services.summarization import SummarizationService


async def get_settings() -> Settings:
    return cached_settings()


@lru_cache
def build_classifier_service() -> ClassifierService:
    return ClassifierService(settings=cached_settings())


async def get_classifier_service() -> ClassifierService:
    return build_classifier_service()


@lru_cache
def build_ner_service() -> NerService:
    return NerService()


async def get_ner_service() -> NerService:
    return build_ner_service()


@lru_cache
def build_summarization_service() -> SummarizationService:
    return SummarizationService(settings=cached_settings())


async def get_summarization_service() -> SummarizationService:
    return build_summarization_service()


@lru_cache
def build_reranker_service() -> RerankerService:
    return RerankerService()


async def get_reranker_service() -> RerankerService:
    return build_reranker_service()
