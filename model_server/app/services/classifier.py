import asyncio
from pathlib import Path
from typing import Any, cast

from app.domain.inference import ClassificationRequest, ClassificationResponse, IssueLabel
from app.infra.config import Settings


class ClassifierUnavailableError(RuntimeError):
    """Raised when the trained classifier artifact is not configured or cannot load."""


class HuggingFaceIssueClassifier:
    def __init__(
        self,
        model_dir: Path,
        tokenizer: Any,
        model: Any,
        torch_module: Any,
    ) -> None:
        self._model_dir = model_dir
        self._tokenizer = tokenizer
        self._model = model
        self._torch = torch_module
        self._model.eval()

    def predict(self, text: str) -> tuple[IssueLabel, float, str]:
        encoded = self._tokenizer(text, truncation=True, max_length=256, return_tensors="pt")
        with self._torch.no_grad():
            outputs = self._model(**encoded)
            probabilities = self._torch.softmax(outputs.logits, dim=-1)[0]
            prediction_index = int(self._torch.argmax(probabilities).item())
            confidence = float(probabilities[prediction_index].item())

        raw_label = str(
            self._model.config.id2label.get(prediction_index, f"LABEL_{prediction_index}")
        )
        label = normalize_label(raw_label, prediction_index)
        return label, confidence, f"hf-distilbert-classifier:{self._model_dir.name}"


class ClassifierService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._classifier: HuggingFaceIssueClassifier | None = None

    async def classify(self, request: ClassificationRequest) -> ClassificationResponse:
        classifier = self._get_classifier()
        text = f"{request.title}\n\n{request.body}".strip()
        label, confidence, model_name = await asyncio.to_thread(classifier.predict, text)
        return ClassificationResponse(label=label, confidence=confidence, model_name=model_name)

    def _get_classifier(self) -> HuggingFaceIssueClassifier:
        if self._classifier is None:
            self._classifier = load_classifier_from_artifact_uri(
                artifact_uri=self._settings.classifier_artifact_uri,
                tracking_uri=self._settings.mlflow_tracking_uri,
            )
        return self._classifier


def load_classifier_from_artifact_uri(
    artifact_uri: str,
    tracking_uri: str | None,
) -> HuggingFaceIssueClassifier:
    model_dir = resolve_model_dir(artifact_uri=artifact_uri, tracking_uri=tracking_uri)

    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        raise ClassifierUnavailableError(
            "Classifier dependencies are missing. Install transformers and torch."
        ) from exc

    try:
        tokenizer = AutoTokenizer.from_pretrained(model_dir)
        model = AutoModelForSequenceClassification.from_pretrained(model_dir)
    except Exception as exc:
        raise ClassifierUnavailableError(
            f"Could not load classifier artifact from {model_dir}"
        ) from exc

    return HuggingFaceIssueClassifier(
        model_dir=model_dir,
        tokenizer=tokenizer,
        model=model,
        torch_module=torch,
    )


def resolve_model_dir(artifact_uri: str, tracking_uri: str | None) -> Path:
    if not artifact_uri:
        raise ClassifierUnavailableError(
            "CLASSIFIER_ARTIFACT_URI is not configured. Set it to a local model directory "
            "or an MLflow artifact URI such as runs:/<run_id>/models/distilbert_classifier."
        )

    local_path = Path(artifact_uri).expanduser()
    if local_path.exists():
        return find_model_dir(local_path)

    if not is_supported_artifact_uri(artifact_uri):
        raise ClassifierUnavailableError(
            "CLASSIFIER_ARTIFACT_URI must be a local path or MLflow artifact URI. "
            f"Got: {artifact_uri}"
        )

    try:
        import mlflow
    except ImportError as exc:
        raise ClassifierUnavailableError(
            "MLflow is required to download classifier artifacts"
        ) from exc

    if tracking_uri:
        mlflow.set_tracking_uri(tracking_uri)
    try:
        downloaded = Path(mlflow.artifacts.download_artifacts(artifact_uri=artifact_uri))
    except Exception as exc:
        raise ClassifierUnavailableError(
            f"Could not download classifier artifact from {artifact_uri}"
        ) from exc
    return find_model_dir(downloaded)


def is_supported_artifact_uri(artifact_uri: str) -> bool:
    return artifact_uri.startswith(("runs:/", "mlflow-artifacts:/", "s3://"))


def find_model_dir(path: Path) -> Path:
    if path.is_file():
        raise ClassifierUnavailableError(
            "Classifier artifact must be an unpacked Hugging Face model directory, "
            f"got file: {path}"
        )
    if (path / "config.json").exists():
        return path

    matches = [candidate for candidate in path.rglob("config.json") if candidate.parent.is_dir()]
    if not matches:
        raise ClassifierUnavailableError(f"No Hugging Face config.json found under {path}")
    return matches[0].parent


def normalize_label(raw_label: str, prediction_index: int) -> IssueLabel:
    lowered = raw_label.lower()
    if lowered in {"bug", "feature", "docs", "question"}:
        return cast(IssueLabel, lowered)

    index_to_label: dict[int, IssueLabel] = {
        0: "bug",
        1: "feature",
        2: "docs",
        3: "question",
    }
    try:
        return index_to_label[prediction_index]
    except KeyError as exc:
        raise ClassifierUnavailableError(
            f"Classifier returned unsupported label {raw_label!r}"
        ) from exc
