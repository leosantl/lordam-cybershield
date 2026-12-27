# backend/tests/isolation/test_api_cross_tenant.py
#
# Task 59 (Milestone M9, linhas 3034-3062 do plano): suite de isolamento
# multi-tenant via API -- confirma que GET /v1/users e GET /v1/audit-logs
# nunca vazam linhas de outro tenant, mesmo quando ambos os tenants tem
# dados no banco ao mesmo tempo. Fixtures (`client_tenant_a`,
# `client_tenant_b`, `tenant_a`, `tenant_b`, `tenant_b_user`) vem de
# tests/conftest.py (Tasks 24/36/43).


def test_tenant_a_cannot_list_tenant_b_users(client_tenant_a, client_tenant_b, tenant_b_user):
    resp = client_tenant_a.get("/v1/users")
    assert resp.status_code in (200, 404)
    ids = [u["id"] for u in resp.json()] if resp.status_code == 200 else []
    assert str(tenant_b_user.id) not in ids


def test_tenant_a_cannot_read_tenant_b_audit_logs(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    client_tenant_b.patch(f"/v1/tenants/{tenant_b.id}", json={"name": "B2"})
    resp = client_tenant_a.get("/v1/audit-logs")
    assert all(row["tenant_id"] != str(tenant_b.id) for row in resp.json()["items"])
