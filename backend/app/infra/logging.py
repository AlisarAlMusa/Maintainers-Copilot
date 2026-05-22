import logging

from app.infra.config import Settings


def configure_logging(settings: Settings) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        import structlog
    except ModuleNotFoundError:
        logging.getLogger(__name__).warning("structlog is not installed; using stdlib logging")
        return

    from app.infra.span_logger import collect_processor

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            collect_processor,   # capture fully-formed events into per-request buffer
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )
