import pytest


@pytest.mark.asyncio
async def test_login_still_returns_401_when_security_event_recording_fails(registered_user, monkeypatch):
    import app.core.security_events as mod

    async def _boom(*args, **kwargs):
        raise RuntimeError("opensearch e postgres de security_events indisponiveis")

    monkeypatch.setattr(mod, "write_security_event", _boom)

    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"})
    # A falha ao registrar o security_event NUNCA deve virar 500 -- login
    # continua se comportando normalmente (401 por senha errada).
    assert resp.status_code == 401
