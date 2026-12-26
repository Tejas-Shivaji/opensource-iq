from fastapi.testclient import TestClient

from app.main import app


def test_public_demo_blocks_plans_and_workspace(monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO_MODE", "1")
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/workspace").status_code == 403
        assert client.post("/api/workspace", json={}).status_code == 403
        assert client.patch("/api/workspace/1", json={}).status_code == 403
        assert client.delete("/api/workspace/1").status_code == 403
        assert client.post("/api/plans", json={}).status_code == 403
