# backend/tests/integration/test_production_guards.py
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, check_production_secrets, get_settings
from app.main import app


def test_public_registration_can_be_closed(monkeypatch):
    monkeypatch.setenv("ALLOW_PUBLIC_REGISTRATION", "false")
    get_settings.cache_clear()
    try:
        resp = TestClient(app).post("/v1/auth/register", json={
            "email": f"x-{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123!", "tenant_name": "X",
        })
    finally:
        get_settings.cache_clear()
    assert resp.status_code == 403


def _settings(**overrides):
    values = {
        "environment": "production",
        "jwt_secret": "a" * 48,
        "vault_master_key": "b" * 44,
        **{name: "postgresql+asyncpg://u:forte123@db/lordam" for name in (
            "database_url_app", "database_url_login_lookup", "database_url_api_key_lookup",
            "database_url_retention_lookup", "database_url_tenant_lookup",
        )},
    }
    return Settings(**{**values, **overrides})


def test_production_accepts_strong_secrets():
    check_production_secrets(_settings())


@pytest.mark.parametrize("overrides", [
    {"jwt_secret": "curto"},
    {"database_url_app": "postgresql+asyncpg://u:change_me_in_env@db/lordam"},
    {"vault_master_key": "change_me_in_env_fernet_key"},
])
def test_production_refuses_default_secrets(overrides):
    with pytest.raises(RuntimeError):
        check_production_secrets(_settings(**overrides))


def test_registration_is_closed_by_default_in_production():
    assert _settings(allow_public_registration=None).registration_open is False
    assert _settings(environment="development", allow_public_registration=None).registration_open is True


def test_invite_rejects_duplicate_email_and_weak_password(client_tenant_a):
    body = {"email": f"dup-{uuid.uuid4().hex[:8]}@example.com", "password": "Secret123!", "role": "analista"}
    assert client_tenant_a.post("/v1/users", json=body).status_code == 201
    assert client_tenant_a.post("/v1/users", json=body).status_code == 409
    assert client_tenant_a.post("/v1/users", json={**body, "password": "123"}).status_code == 422


def test_same_email_in_two_tenants_logs_in_by_password():
    client = TestClient(app)
    email = f"duas-{uuid.uuid4().hex[:8]}@example.com"
    for password, tenant in (("Primeira123!", "Um"), ("Segunda123!", "Dois")):
        assert client.post("/v1/auth/register", json={
            "email": email, "password": password, "tenant_name": tenant,
        }).status_code == 201
    for password in ("Primeira123!", "Segunda123!"):
        assert client.post("/v1/auth/login", json={"email": email, "password": password}).status_code == 200
