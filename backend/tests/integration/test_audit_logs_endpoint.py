def test_audit_logs_only_show_own_tenant(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    client_tenant_a.patch(f"/v1/tenants/{tenant_a.id}", json={"name": "A2"})
    resp = client_tenant_a.get("/v1/audit-logs")
    assert resp.status_code == 200
    assert all(row["tenant_id"] == str(tenant_a.id) for row in resp.json()["items"])

    resp_b = client_tenant_b.get("/v1/audit-logs")
    assert all(row["tenant_id"] != str(tenant_a.id) for row in resp_b.json()["items"])
