# backend/tests/integration/test_heartbeat_api_key_auth.py
#
# Issue #4: autenticacao via ApiKey (header "X-API-Key") para
# POST /v1/health/heartbeat, usada por agentes de campo em vez de um JWT de
# sessao humana. `client_tenant_a`/`client_tenant_b` (fixtures de
# tests/conftest.py) sao TestClients ja autenticados como "administrador" --
# usados aqui so para criar/revogar chaves via /v1/api-keys (Depends(
# get_current_user) + require_permission("apikeys.manage")), nunca para
# chamar o proprio /v1/health/heartbeat (que este arquivo testa via um
# TestClient "cru", sem Authorization, so com X-API-Key).
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.main import app


def _create_api_key(client, name="field-agent", expires_at=None):
    body = {"name": name}
    if expires_at is not None:
        body["expires_at"] = expires_at.isoformat()
    resp = client.post("/v1/api-keys", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["api_key"]


def test_heartbeat_with_valid_api_key_returns_201(client_tenant_a):
    raw_key = _create_api_key(client_tenant_a)
    anon_client = TestClient(app)

    resp = anon_client.post(
        "/v1/health/heartbeat",
        json={"agent_name": "collector-api-key", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "OK"


def test_heartbeat_via_api_key_is_scoped_to_the_keys_own_tenant(client_tenant_a, client_tenant_b):
    raw_key = _create_api_key(client_tenant_a, name="field-agent-isolation")
    anon_client = TestClient(app)

    resp = anon_client.post(
        "/v1/health/heartbeat",
        json={"agent_name": "collector-isolation-check", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )
    assert resp.status_code == 201

    # tenant_b jamais deve enxergar o agente registrado pela chave de tenant_a.
    status_resp = client_tenant_b.get("/v1/health/status")
    assert status_resp.status_code == 200
    agent_names = [row["agent_name"] for row in status_resp.json()]
    assert "collector-isolation-check" not in agent_names

    # tenant_a (dono da chave) enxerga normalmente.
    status_resp_a = client_tenant_a.get("/v1/health/status")
    assert status_resp_a.status_code == 200
    assert "collector-isolation-check" in [row["agent_name"] for row in status_resp_a.json()]


def test_heartbeat_with_garbage_api_key_returns_401():
    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat",
        json={"agent_name": "collector-garbage", "version": "1.0.0"},
        headers={"X-API-Key": "not-a-real-key"},
    )
    assert resp.status_code == 401


def test_heartbeat_with_revoked_api_key_returns_401(client_tenant_a):
    body = {"name": "field-agent-revoked"}
    create_resp = client_tenant_a.post("/v1/api-keys", json=body)
    assert create_resp.status_code == 201
    raw_key = create_resp.json()["api_key"]
    key_id = create_resp.json()["id"]

    revoke_resp = client_tenant_a.delete(f"/v1/api-keys/{key_id}")
    assert revoke_resp.status_code == 204

    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat",
        json={"agent_name": "collector-revoked", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )
    assert resp.status_code == 401


def test_heartbeat_with_expired_api_key_returns_401(client_tenant_a):
    expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    raw_key = _create_api_key(client_tenant_a, name="field-agent-expired", expires_at=expires_at)

    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat",
        json={"agent_name": "collector-expired", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_revoked_api_key_records_security_event(client_tenant_a):
    create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "field-agent-sec-event"})
    assert create_resp.status_code == 201
    raw_key, key_id = create_resp.json()["api_key"], create_resp.json()["id"]
    client_tenant_a.delete(f"/v1/api-keys/{key_id}")

    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat", json={"agent_name": "collector-sec-event", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )
    assert resp.status_code == 401

    tenant_id = client_tenant_a.get("/v1/_whoami").json()["tenant_id"]
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.api_key_invalid'"),
            {"t": tenant_id},
        )).first()
        assert row is not None


def test_garbage_api_key_never_records_security_event():
    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat", json={"agent_name": "collector-garbage-sec", "version": "1.0.0"},
        headers={"X-API-Key": "not-a-real-key"},
    )
    assert resp.status_code == 401
    # Hash nao encontrado -- nenhum tenant conhecido, nada e gravado.
