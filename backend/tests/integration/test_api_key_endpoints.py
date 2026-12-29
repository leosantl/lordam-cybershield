# backend/tests/integration/test_api_key_endpoints.py
#
# Issue #4: CRUD de /v1/api-keys. `client_tenant_a`/`client_tenant_b`
# (administrador) e `client_tenant_a_as_cliente` (cliente, sem
# "apikeys.manage") vem de tests/conftest.py.


def test_administrador_can_create_list_and_revoke_own_tenant_key(client_tenant_a):
    create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "ci-pipeline"})
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["name"] == "ci-pipeline"
    assert body["api_key"].startswith("lordam_")
    key_id = body["id"]

    list_resp = client_tenant_a.get("/v1/api-keys")
    assert list_resp.status_code == 200
    rows = list_resp.json()
    assert any(r["id"] == key_id for r in rows)
    for row in rows:
        assert "key_hash" not in row
        assert "api_key" not in row

    delete_resp = client_tenant_a.delete(f"/v1/api-keys/{key_id}")
    assert delete_resp.status_code == 204

    list_resp_after = client_tenant_a.get("/v1/api-keys")
    revoked_row = next(r for r in list_resp_after.json() if r["id"] == key_id)
    assert revoked_row["is_active"] is False


def test_create_response_contains_raw_key_exactly_once(client_tenant_a):
    create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "raw-key-once"})
    assert create_resp.status_code == 201
    body = create_resp.json()
    raw_key = body["api_key"]

    list_resp = client_tenant_a.get("/v1/api-keys")
    assert list_resp.status_code == 200
    for row in list_resp.json():
        assert raw_key not in row.values()


def test_cliente_cannot_create_list_or_revoke_api_keys(client_tenant_a, client_tenant_a_as_cliente):
    create_resp = client_tenant_a_as_cliente.post("/v1/api-keys", json={"name": "should-fail"})
    assert create_resp.status_code == 403

    list_resp = client_tenant_a_as_cliente.get("/v1/api-keys")
    assert list_resp.status_code == 403

    admin_create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "owned-by-admin"})
    key_id = admin_create_resp.json()["id"]
    delete_resp = client_tenant_a_as_cliente.delete(f"/v1/api-keys/{key_id}")
    assert delete_resp.status_code == 403


def test_revoking_another_tenants_key_returns_404_not_403(client_tenant_a, client_tenant_b):
    create_resp = client_tenant_b.post("/v1/api-keys", json={"name": "tenant-b-key"})
    assert create_resp.status_code == 201
    key_id = create_resp.json()["id"]

    delete_resp = client_tenant_a.delete(f"/v1/api-keys/{key_id}")
    assert delete_resp.status_code == 404
