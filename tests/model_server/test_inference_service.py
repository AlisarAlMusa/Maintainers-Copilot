import asyncio
import importlib
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace


@contextmanager
def model_server_modules() -> Iterator[tuple[ModuleType, ModuleType, ModuleType, ModuleType]]:
    old_path = list(sys.path)
    old_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "app" or name.startswith("app.")
    }
    for name in list(old_modules):
        sys.modules.pop(name, None)

    sys.path.insert(0, str(Path("model_server").resolve()))
    try:
        config_module = importlib.import_module("app.infra.config")
        domain_module = importlib.import_module("app.domain.inference")
        ner_module = importlib.import_module("app.services.ner")
        summarization_module = importlib.import_module("app.services.summarization")
        classifier_module = importlib.import_module("app.services.classifier")
        yield config_module, domain_module, ner_module, summarization_module, classifier_module
    finally:
        for name in [name for name in sys.modules if name == "app" or name.startswith("app.")]:
            sys.modules.pop(name, None)
        sys.modules.update(old_modules)
        sys.path = old_path


def test_deterministic_ner_extracts_code_shaped_entities() -> None:
    with model_server_modules() as (_, domain_module, ner_module, _, _):
        service = ner_module.NerService()
        request = domain_module.NerRequest(
            text=(
                "In `read_csv()` pd.DataFrame fails in pandas/core/frame.py "
                "with ValueError on Python 3.12."
            )
        )

        response = asyncio.run(service.extract_entities(request))

    labels_by_text = {entity.text: entity.label for entity in response.entities}
    assert labels_by_text["read_csv()"] == "CODE_SPAN"
    assert labels_by_text["pd.DataFrame"] == "DOTTED_API"
    assert labels_by_text["pandas/core/frame.py"] == "FILE_PATH"
    assert labels_by_text["ValueError"] == "EXCEPTION"
    assert labels_by_text["Python 3.12"] == "VERSION"
    assert response.model_name == "deterministic-code-ner-v1"


def test_deterministic_ner_returns_empty_for_plain_text() -> None:
    with model_server_modules() as (_, domain_module, ner_module, _, _):
        service = ner_module.NerService()
        response = asyncio.run(
            service.extract_entities(
                domain_module.NerRequest(text="This is a plain maintainer note.")
            )
        )

    assert response.entities == []


def test_summarizer_falls_back_when_azure_is_missing() -> None:
    with model_server_modules() as (config_module, domain_module, _, summarization_module, _):
        service = summarization_module.SummarizationService(settings=config_module.Settings())
        response = asyncio.run(
            service.summarize(
                domain_module.SummaryRequest(
                    text="First sentence. Second sentence. Third sentence.",
                    max_sentences=2,
                )
            )
        )

    assert response.summary == "First sentence. Second sentence."
    assert response.model_name == "extractive-summary-fallback"


def test_summarizer_uses_azure_when_configured(monkeypatch) -> None:
    with model_server_modules() as (config_module, domain_module, _, summarization_module, _):
        service = summarization_module.SummarizationService(
            settings=config_module.Settings(
                azure_openai_endpoint="https://example.openai.azure.com",
                azure_openai_api_key="key",
                azure_openai_api_version="2024-02-15-preview",
                azure_openai_chat_deployment="chat",
            )
        )

        async def fake_summarize_with_azure(text: str, max_sentences: int) -> tuple[str, str]:
            return f"summary:{max_sentences}:{text[:5]}", "azure-openai-summary"

        monkeypatch.setattr(service, "_summarize_with_azure", fake_summarize_with_azure)
        response = asyncio.run(
            service.summarize(domain_module.SummaryRequest(text="abcdefg", max_sentences=3))
        )

    assert response.summary == "summary:3:abcde"
    assert response.model_name == "azure-openai-summary"


def test_classifier_requires_configured_artifact() -> None:
    with model_server_modules() as (
        config_module,
        domain_module,
        _,
        _,
        classifier_module,
    ):
        service = classifier_module.ClassifierService(settings=config_module.Settings())

        try:
            asyncio.run(
                service.classify(domain_module.ClassificationRequest(title="BUG: failing import"))
            )
        except classifier_module.ClassifierUnavailableError as exc:
            error = str(exc)
        else:
            raise AssertionError("Expected classifier config error")

    assert "CLASSIFIER_ARTIFACT_URI is not configured" in error


def test_classifier_uses_artifact_backed_predictor(monkeypatch) -> None:
    with model_server_modules() as (
        config_module,
        domain_module,
        _,
        _,
        classifier_module,
    ):
        fake_classifier = SimpleNamespace(predict=lambda text: ("docs", 0.91, "fake-hf"))

        def fake_load_classifier(artifact_uri: str, tracking_uri: str | None) -> object:
            assert artifact_uri == "tests/fixtures/model"
            assert tracking_uri == "http://localhost:5001"
            return fake_classifier

        monkeypatch.setattr(
            classifier_module,
            "load_classifier_from_artifact_uri",
            fake_load_classifier,
        )
        service = classifier_module.ClassifierService(
            settings=config_module.Settings(
                classifier_artifact_uri="tests/fixtures/model",
                mlflow_tracking_uri="http://localhost:5001",
            )
        )
        response = asyncio.run(
            service.classify(
                domain_module.ClassificationRequest(title="DOC: wrong docs", body="Fix README")
            )
        )

    assert response.label == "docs"
    assert response.confidence == 0.91
    assert response.model_name == "fake-hf"
