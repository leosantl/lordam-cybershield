from fastapi.testclient import TestClient
from app.main import app
from app.core.security import create_access_token

def test_request_without_token_is_401():
    client = TestClient(app)
    resp = client.get("/v1/_whoami")
    assert resp.status_code == 401

def test_request_with_valid_token_sets_tenant_from_session():
    token = create_access_token({"sub": "u1", "tenant_id": "11111111-1111-1111-1111-111111111111", "role": "administrador"})
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == "11111111-1111-1111-1111-111111111111"

def test_client_cannot_override_tenant_via_header():
    token = create_access_token({"sub": "u1", "tenant_id": "11111111-1111-1111-1111-111111111111", "role": "administrador"})
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={
        "Authorization": f"Bearer {token}",
        "X-Tenant-Id": "22222222-2222-2222-2222-222222222222",
    })
    assert resp.json()["tenant_id"] == "11111111-1111-1111-1111-111111111111"
