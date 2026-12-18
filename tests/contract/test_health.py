from fastapi.testclient import TestClient

from creditlens.api.app import create_app
from creditlens.config import Settings


def test_health_returns_ok_without_touching_the_databases() -> None:
    # sem `with`, o lifespan não roda: nenhum banco é alcançado
    settings = Settings("mongodb://127.0.0.1:1", "x", "postgresql://127.0.0.1:1/x")
    response = TestClient(create_app(settings)).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
