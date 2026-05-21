import structlog

from app.infra.config import Settings

log = structlog.get_logger(__name__)


def configure_tracing(settings: Settings, service_name: str) -> None:
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ModuleNotFoundError:
        log.warning("tracing.disabled", reason="opentelemetry packages not installed")
        return

    resource = Resource.create({"service.name": service_name, "deployment.environment": settings.app_env})
    provider = TracerProvider(resource=resource)

    try:
        exporter = OTLPSpanExporter(endpoint=settings.otlp_endpoint, insecure=True)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        log.info("tracing.configured", endpoint=settings.otlp_endpoint, service=service_name)
    except Exception as exc:
        log.warning("tracing.exporter_failed", error=str(exc))

    trace.set_tracer_provider(provider)
