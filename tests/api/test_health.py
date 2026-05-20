from fastapi.testclient import TestClient

from app.infra.config import Settings, get_settings
from app.main import create_app


def test_api_health_endpoint() -> None:
    app = create_app(Settings(strict_boot=False))

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"service": "api", "status": "ok"}
    get_settings.override = None
    get_settings.cache_clear()
