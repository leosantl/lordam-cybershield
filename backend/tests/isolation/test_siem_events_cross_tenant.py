# backend/tests/isolation/test_siem_events_cross_tenant.py
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


def test_tenant_a_never_sees_tenant_b_events(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z", "marker": "a"})
    index_event_sync(str(tenant_b.id), "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z", "marker": "b"})
    client = get_opensearch_client()
    client.indices.refresh(index=_tenant_index_name(str(tenant_a.id)))
    client.indices.refresh(index=_tenant_index_name(str(tenant_b.id)))

    resp_a = client_tenant_a.get("/v1/siem/events")
    assert resp_a.status_code == 200
    details_a = [e.get("detail") for e in resp_a.json()["items"]]
    assert not any(d and d.get("marker") == "b" for d in details_a)

    resp_b = client_tenant_b.get("/v1/siem/events")
    assert resp_b.status_code == 200
    details_b = [e.get("detail") for e in resp_b.json()["items"]]
    assert not any(d and d.get("marker") == "a" for d in details_b)
