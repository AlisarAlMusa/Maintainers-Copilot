from __future__ import annotations

import importlib
from typing import Any

from app.infra.config import Settings, get_settings


class ModelRegistryError(RuntimeError):
    """Raised when MLflow registry access fails."""


def load_model_from_registry(
    model_name: str,
    stage: str = "Production",
    settings: Settings | None = None,
) -> Any:
    resolved_settings = settings or get_settings()
    tracking_uri = resolved_settings.mlflow_tracking_uri
    if not tracking_uri:
        raise ModelRegistryError("MLFLOW_TRACKING_URI is not configured")

    model_uri = f"models:/{model_name}/{stage}"
    try:
        mlflow: Any = importlib.import_module("mlflow")

        mlflow.set_tracking_uri(tracking_uri)
        return mlflow.pyfunc.load_model(model_uri)
    except Exception as exc:
        raise ModelRegistryError(
            f"Could not load MLflow model '{model_name}' at stage/alias '{stage}' "
            f"from {tracking_uri}"
        ) from exc
