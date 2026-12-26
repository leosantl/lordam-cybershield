# backend/tests/integration/test_readyz.py
from fastapi.testclient import TestClient
from app.main import app

def test_readyz_ok_when_db_reachable():
    client = TestClient(app)
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

def test_readyz_503_when_db_unreachable(monkeypatch):
    import app.main as main_mod
    async def boom():
        raise ConnectionError("db down")
    monkeypatch.setattr(main_mod, "check_db_connection", boom)
    client = TestClient(app)
    resp = client.get("/readyz")
    assert resp.status_code == 503
