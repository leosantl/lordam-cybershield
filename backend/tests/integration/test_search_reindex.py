# backend/tests/integration/test_search_reindex.py
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app
from app.services.opensearch_client import get_opensearch_client
from app.services.search_reindex import reindex_tenant


@pytest.mark.asyncio
async def test_reindex_rebuilds_the_search_index_without_duplicates(registered_user):
    client = TestClient(app)
    tenant_id = registered_user["tenant_id"]
    for _ in range(2):
        client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "errada"})

    search = get_opensearch_client()
    index = f"siem-{tenant_id}"
    search.indices.delete(index=index, ignore=[404])  # como depois de uma restauracao

    assert await reindex_tenant(tenant_id) == 2
    assert await reindex_tenant(tenant_id) == 2  # rodar de novo nao duplica

    hits = search.search(index=index, body={"query": {"match_all": {}}})["hits"]
    assert hits["total"]["value"] == 2
    assert {h["_source"]["event_type"] for h in hits["hits"]} == {"auth.login_failed"}
    assert {h["_source"]["source"] for h in hits["hits"]} == {"security"}
    uuid.UUID(hits["hits"][0]["_id"])

    newest_first = client.get("/v1/siem/events", headers=_analyst_headers(registered_user)).json()["items"]
    dates = [item["created_at"] for item in newest_first]
    assert len(dates) == 2 and dates == sorted(dates, reverse=True)


def _analyst_headers(registered_user):
    token = create_access_token({
        "sub": registered_user["id"], "tenant_id": registered_user["tenant_id"], "role": "analista",
    })
    return {"Authorization": f"Bearer {token}"}
