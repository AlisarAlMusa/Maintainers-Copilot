from pathlib import Path


def test_model_server_exposes_required_routes() -> None:
    routes = Path("model_server/app/api/routes/inference.py").read_text(encoding="utf-8")

    assert '@router.post("/classify"' in routes
    assert '@router.post("/ner"' in routes
    assert '@router.post("/summarize"' in routes


def test_model_server_is_in_compose_stack() -> None:
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")

    assert "model-server:" in compose
    assert "dockerfile: model_server/Dockerfile" in compose
