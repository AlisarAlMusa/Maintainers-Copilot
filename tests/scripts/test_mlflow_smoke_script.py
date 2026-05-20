import importlib


def test_mlflow_smoke_script_imports_without_running() -> None:
    module = importlib.import_module("scripts.test_mlflow_logging")

    assert module.EXPERIMENT_NAME == "local-mlflow-smoke-test"
