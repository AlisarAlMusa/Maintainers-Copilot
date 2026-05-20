from types import SimpleNamespace

import pytest
from app.infra.config import Settings
from app.services.model_registry import ModelRegistryError, load_model_from_registry


def test_load_model_from_registry_uses_models_uri(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: dict[str, str] = {}
    fake_model = object()

    def set_tracking_uri(uri: str) -> None:
        calls["tracking_uri"] = uri

    def load_model(model_uri: str) -> object:
        calls["model_uri"] = model_uri
        return fake_model

    fake_mlflow = SimpleNamespace(
        set_tracking_uri=set_tracking_uri,
        pyfunc=SimpleNamespace(load_model=load_model),
    )
    monkeypatch.setitem(__import__("sys").modules, "mlflow", fake_mlflow)

    settings = Settings(mlflow_tracking_uri="http://localhost:5000")
    loaded = load_model_from_registry("classifier", stage="Production", settings=settings)

    assert loaded is fake_model
    assert calls == {
        "tracking_uri": "http://localhost:5000",
        "model_uri": "models:/classifier/Production",
    }


def test_load_model_from_registry_wraps_missing_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def load_model(_model_uri: str) -> object:
        raise RuntimeError("missing")

    fake_mlflow = SimpleNamespace(
        set_tracking_uri=lambda _uri: None,
        pyfunc=SimpleNamespace(load_model=load_model),
    )
    monkeypatch.setitem(__import__("sys").modules, "mlflow", fake_mlflow)

    settings = Settings(mlflow_tracking_uri="http://localhost:5000")
    with pytest.raises(ModelRegistryError, match="Could not load MLflow model"):
        load_model_from_registry("missing-model", settings=settings)
