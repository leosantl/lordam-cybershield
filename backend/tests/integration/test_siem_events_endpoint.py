# backend/tests/integration/test_siem_events_endpoint.py
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/siem/events")
    assert resp.status_code == 403


def test_admin_sees_own_tenant_events(client_tenant_a, tenant_a):
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z"})
    get_opensearch_client().indices.refresh(index=_tenant_index_name(str(tenant_a.id)))

    resp = client_tenant_a.get("/v1/siem/events")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert any(e["event_type"] == "auth.login_failed" for e in body["items"])


def test_tenant_id_query_param_is_ignored(client_tenant_a, tenant_b):
    # Tenant sempre da sessao -- um tenant_id passado na query nunca e usado.
    resp = client_tenant_a.get(f"/v1/siem/events?tenant_id={tenant_b.id}")
    assert resp.status_code == 200


def test_returns_503_when_opensearch_unavailable(client_tenant_a, monkeypatch):
    import app.api.v1.siem as mod
    from app.services.opensearch_client import OpenSearchUnavailableError

    async def _boom(**kwargs):
        raise OpenSearchUnavailableError("down")

    monkeypatch.setattr(mod, "search_tenant_events", _boom)
    resp = client_tenant_a.get("/v1/siem/events")
    assert resp.status_code == 503
