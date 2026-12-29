import uuid

import pytest
from sqlalchemy import text

from app.core.security_events import record_security_event_best_effort
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_record_best_effort_persists_row():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="BestEffort", slug=f"best-effort-{tid}"))
        await session.commit()

    await record_security_event_best_effort(tenant_id=str(tid), event_type="auth.login_failed", ip_address="203.0.113.1")

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t"), {"t": str(tid)}
        )).one()
        assert row.event_type == "auth.login_failed"


@pytest.mark.asyncio
async def test_record_best_effort_swallows_postgres_failure(monkeypatch):
    import app.core.security_events as mod

    async def _boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(mod, "write_security_event", _boom)
    # Nao deve levantar, mesmo com o Postgres indisponivel.
    await record_security_event_best_effort(tenant_id=str(uuid.uuid4()), event_type="auth.login_failed")
