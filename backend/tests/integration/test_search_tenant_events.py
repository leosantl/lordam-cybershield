# backend/tests/integration/test_search_tenant_events.py
import uuid

import pytest

from app.services.opensearch_client import get_opensearch_client, index_event_sync, search_tenant_events, _tenant_index_name


@pytest.mark.asyncio
async def test_search_returns_events_and_total():
    tenant_id = f"search-{uuid.uuid4()}"
    index_event_sync(tenant_id, "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z"})
    get_opensearch_client().indices.refresh(index=_tenant_index_name(tenant_id))

    hits, total = await search_tenant_events(tenant_id=tenant_id, limit=50, offset=0)
    assert total == 1
    assert hits[0]["_source"]["event_type"] == "auth.login_failed"


@pytest.mark.asyncio
async def test_search_on_unknown_tenant_returns_empty_not_error():
    hits, total = await search_tenant_events(tenant_id=f"never-indexed-{uuid.uuid4()}", limit=50, offset=0)
    assert hits == []
    assert total == 0
