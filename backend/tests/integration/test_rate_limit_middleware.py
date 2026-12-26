from fastapi.testclient import TestClient
from app.main import app

def test_exceeding_rate_limit_returns_429(client_tenant_a_token):
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {client_tenant_a_token}"}
    for _ in range(20):
        client.get("/v1/_whoami", headers=headers)
    resp = client.get("/v1/_whoami", headers=headers)
    assert resp.status_code == 429
