def test_cliente_cannot_read_health_status(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/health/status")
    assert resp.status_code == 403

def test_analista_can_read_health_status(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/health/status")
    assert resp.status_code == 200
