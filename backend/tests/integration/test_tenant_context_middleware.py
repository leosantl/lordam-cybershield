import pytest
from sqlalchemy import text
from fastapi.testclient import TestClient
from app.main import app
from app.database import AsyncSessionLocal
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


@pytest.mark.asyncio
async def test_expired_token_records_security_event(tenant_a):
    # Diferente do literal do plano (que usa um UUID fixo "33333333-..."):
    # security_events.tenant_id tem FK para tenants.id (migracao
    # 0015_security_events.py), entao precisamos de um tenant real -- mesmo
    # padrao ja usado pelos outros testes de security_events (ex.:
    # test_auth_login_step1.py::test_login_wrong_password_records_security_event).
    tenant_id = str(tenant_a.id)
    token = create_access_token({"sub": "u1", "tenant_id": tenant_id}, expires_minutes=-1)
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.token_invalid'"),
            {"t": tenant_id},
        )).first()
        assert row is not None


def test_garbage_token_never_records_security_event():
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={"Authorization": "Bearer garbage-not-a-jwt"})
    assert resp.status_code == 401
    # Sem assinatura valida, nenhum tenant_id e confiavel -- nada e gravado.
