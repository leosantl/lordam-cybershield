# backend/tests/unit/test_opensearch_client_indexing.py
import asyncio

import pytest

from app.services.opensearch_client import fire_and_forget_index, index_event_async


def test_tenant_index_name_is_prefixed():
    from app.services.opensearch_client import _tenant_index_name

    assert _tenant_index_name("abc-123") == "siem-abc-123"


@pytest.mark.asyncio
async def test_index_event_async_swallows_client_failure(monkeypatch):
    import app.services.opensearch_client as mod

    def _boom(*args, **kwargs):
        raise ConnectionError("opensearch down")

    monkeypatch.setattr(mod, "index_event_sync", _boom)
    # Nao deve levantar -- indexacao e sempre best-effort.
    await index_event_async("tenant-x", "security", {"event_type": "auth.login_failed"})


@pytest.mark.asyncio
async def test_fire_and_forget_index_does_not_block(monkeypatch):
    import app.services.opensearch_client as mod

    called = asyncio.Event()

    async def _fake_index_event_async(tenant_id, source, event):
        called.set()

    monkeypatch.setattr(mod, "index_event_async", _fake_index_event_async)
    fire_and_forget_index("tenant-x", "security", {"event_type": "auth.login_failed"})
    await asyncio.wait_for(called.wait(), timeout=1)
