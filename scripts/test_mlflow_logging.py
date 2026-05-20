from __future__ import annotations

import importlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

EXPERIMENT_NAME = "local-mlflow-smoke-test"


def read_dotenv_value(name: str, path: Path = Path(".env")) -> str | None:
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        if key == name:
            return value.strip().strip('"').strip("'")
    return None


def get_tracking_uri() -> str:
    tracking_uri = os.environ.get("MLFLOW_TRACKING_URI") or read_dotenv_value("MLFLOW_TRACKING_URI")
    if not tracking_uri:
        raise RuntimeError("Set MLFLOW_TRACKING_URI before running the MLflow smoke test")
    return tracking_uri


def main() -> None:
    mlflow: Any = importlib.import_module("mlflow")

    tracking_uri = get_tracking_uri()
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_path = Path(tmpdir) / "smoke_test_artifact.json"
        artifact_path.write_text(
            json.dumps({"status": "ok", "source": "scripts/test_mlflow_logging.py"}, indent=2),
            encoding="utf-8",
        )

        with mlflow.start_run(run_name="local-smoke-test") as run:
            mlflow.log_param("smoke_param", "hello-mlflow")
            mlflow.log_metric("smoke_metric", 1.0)
            mlflow.log_artifact(str(artifact_path), artifact_path="smoke")

            try:
                sklearn_dummy: Any = importlib.import_module("sklearn.dummy")
                sklearn_datasets: Any = importlib.import_module("sklearn.datasets")

                features, target = sklearn_datasets.load_iris(return_X_y=True)
                model = sklearn_dummy.DummyClassifier(strategy="most_frequent")
                model.fit(features, target)
                mlflow.sklearn.log_model(model, artifact_path="dummy_sklearn_model")
            except Exception as exc:
                print(f"skipping sklearn model logging: {exc}")

            print(f"run_id={run.info.run_id}")
            print(f"artifact_uri={mlflow.get_artifact_uri()}")


if __name__ == "__main__":
    main()
