def test_admin_sees_only_own_tenant(client_tenant_a, tenant_a):
    resp = client_tenant_a.get("/v1/tenants")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["id"] == str(tenant_a.id)


def test_admin_sees_only_own_tenant_with_other_tenant_present(client_tenant_a, tenant_a, tenant_b):
    # Reforco do teste acima (nao literal do plano): com um segundo tenant
    # presente no banco, confirma que o isolamento vem mesmo do RLS
    # filtrando por app.current_tenant_id, e nao apenas do fato de so
    # existir um tenant na base nesse momento do teste.
    resp = client_tenant_a.get("/v1/tenants")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["id"] == str(tenant_a.id)
    assert body[0]["id"] != str(tenant_b.id)


def test_non_admin_cannot_update_tenant(client_tenant_a_as_cliente, tenant_a):
    resp = client_tenant_a_as_cliente.patch(f"/v1/tenants/{tenant_a.id}", json={"name": "X"})
    assert resp.status_code == 403


def test_admin_can_update_tenant(client_tenant_a, tenant_a):
    resp = client_tenant_a.patch(f"/v1/tenants/{tenant_a.id}", json={"name": "Tenant A Renamed"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Tenant A Renamed"
