# backend/tests/isolation/test_security_event_never_leaks_secret.py
#
# Mesmo padrao de rigor ja usado para ApiKey na Fase 1
# (test_api_key_model_has_no_plaintext_key_column): nenhum ponto de captura
# desta fase deve persistir senha, codigo MFA, token JWT ou chave de API em
# texto puro em security_events.detail.
import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_login_failed_detail_never_contains_password(registered_user):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    secret_password = "SuperSecret123!"
    client.post("/v1/auth/login", json={"email": registered_user["email"], "password": secret_password})

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": registered_user["tenant_id"]}
        )
        rows = (await session.execute(
            text("SELECT detail::text AS detail_text FROM security_events WHERE tenant_id = :t"),
            {"t": registered_user["tenant_id"]},
        )).all()
        for row in rows:
            assert row.detail_text is None or secret_password not in row.detail_text


@pytest.mark.asyncio
async def test_api_key_invalid_detail_never_contains_raw_key(client_tenant_a):
    create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "field-agent-leak-check"})
    raw_key = create_resp.json()["api_key"]
    client_tenant_a.delete(f"/v1/api-keys/{create_resp.json()['id']}")

    from fastapi.testclient import TestClient
    from app.main import app

    TestClient(app).post(
        "/v1/health/heartbeat", json={"agent_name": "collector-leak-check", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )

    tenant_id = client_tenant_a.get("/v1/_whoami").json()["tenant_id"]
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        rows = (await session.execute(
            text("SELECT detail::text AS detail_text FROM security_events WHERE tenant_id = :t"), {"t": tenant_id}
        )).all()
        for row in rows:
            assert row.detail_text is None or raw_key not in row.detail_text
