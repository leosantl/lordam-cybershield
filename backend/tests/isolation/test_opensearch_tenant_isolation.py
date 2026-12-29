# backend/tests/isolation/test_opensearch_tenant_isolation.py
#
# Roda contra uma instancia real de OpenSearch (`make up` ou o servico de CI
# da Task 22) -- nao mockada, mesmo rigor dos testes de isolamento Postgres
# da Fase 1.
import time
import uuid

from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


def test_tenant_a_index_never_returns_tenant_b_document():
    tenant_a, tenant_b = f"isoa-{uuid.uuid4()}", f"isob-{uuid.uuid4()}"
    index_event_sync(tenant_a, "security", {"event_type": "auth.login_failed", "marker": "only-a"})
    index_event_sync(tenant_b, "security", {"event_type": "auth.login_failed", "marker": "only-b"})

    client = get_opensearch_client()
    client.indices.refresh(index=_tenant_index_name(tenant_a))
    client.indices.refresh(index=_tenant_index_name(tenant_b))

    result_a = client.search(index=_tenant_index_name(tenant_a), body={"query": {"match_all": {}}})
    markers_a = [hit["_source"]["marker"] for hit in result_a["hits"]["hits"]]
    assert markers_a == ["only-a"]

    # Uma busca que tentasse "vazar" usando o indice errado simplesmente nao
    # acha nada -- nao ha filtro de aplicacao para esquecer.
    result_cross = client.search(index=_tenant_index_name(tenant_a), body={"query": {"term": {"marker": "only-b"}}})
    assert result_cross["hits"]["hits"] == []
