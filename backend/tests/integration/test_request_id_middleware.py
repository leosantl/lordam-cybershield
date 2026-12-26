from fastapi.testclient import TestClient
from app.main import app

def test_request_id_is_echoed_back():
    client = TestClient(app)
    resp = client.get("/healthz", headers={"X-Request-Id": "abc-123"})
    assert resp.headers["X-Request-Id"] == "abc-123"

def test_request_id_is_generated_when_absent():
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.headers["X-Request-Id"]
