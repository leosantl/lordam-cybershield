def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/dashboard/summary")
    assert resp.status_code == 403


def test_administrador_sees_summary_with_default_shape(client_tenant_a):
    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["period_hours"] == 24
    assert body["alerts"] == {"aberto": 0, "reconhecido": 0, "resolvido": 0}
    assert body["notifications"] == {"pendente": 0, "enviado": 0, "falhou": 0, "falhou_definitivo": 0}


def test_analista_can_also_see_summary(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/dashboard/summary")
    assert resp.status_code == 200
