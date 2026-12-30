def test_audit_logs_only_show_own_tenant(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    client_tenant_a.patch(f"/v1/tenants/{tenant_a.id}", json={"name": "A2"})
    resp = client_tenant_a.get("/v1/audit-logs")
    assert resp.status_code == 200
    assert all(row["tenant_id"] == str(tenant_a.id) for row in resp.json()["items"])

    resp_b = client_tenant_b.get("/v1/audit-logs")
    assert all(row["tenant_id"] != str(tenant_a.id) for row in resp_b.json()["items"])


# Fix pos-auditoria de seguranca (achado ALTO-1): faltava require_permission
# nesta rota -- o papel "cliente" (permissoes vazias) conseguia ler toda a
# trilha de auditoria do tenant.
def test_cliente_cannot_read_audit_logs(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/audit-logs")
    assert resp.status_code == 403


def test_analista_can_read_audit_logs(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/audit-logs")
    assert resp.status_code == 200
