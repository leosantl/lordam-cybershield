# backend/tests/integration/test_auth_register.py
#
# Teste literal do plano (Task 29, linhas 1592-1607). A implementacao em
# app/api/v1/auth.py reordena o set_config/insert do Tenant em relacao ao
# codigo literal do plano (ver comentario em app/api/v1/auth.py) por causa
# da FORCE ROW LEVEL SECURITY em `tenants` (Task 23) -- mas o teste em si
# e o mesmo, pois so observa o resultado HTTP do endpoint.
from fastapi.testclient import TestClient
from app.main import app


def test_register_creates_tenant_and_admin_user():
    client = TestClient(app)
    resp = client.post("/v1/auth/register", json={
        "email": "owner@newco.com", "password": "Secret123!", "tenant_name": "NewCo",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "owner@newco.com"
    assert "tenant_id" in body


def test_register_duplicate_email_in_new_tenant_is_ok_different_tenants():
    client = TestClient(app)
    r1 = client.post("/v1/auth/register", json={"email": "dup@x.com", "password": "Secret123!", "tenant_name": "T1"})
    r2 = client.post("/v1/auth/register", json={"email": "dup@x.com", "password": "Secret123!", "tenant_name": "T2"})
    assert r1.status_code == 201 and r2.status_code == 201
