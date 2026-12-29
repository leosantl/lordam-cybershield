import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.jobs.retention_job import run_retention_for_tenant
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_retention_deletes_only_expired_rows():
    tid = uuid.uuid4()
    old = datetime.now(timezone.utc) - timedelta(days=100)
    recent = datetime.now(timezone.utc) - timedelta(days=1)

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="Retention", slug=f"retention-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, 'auth.login_failed', :created_at)"
        ), {"t": str(tid), "created_at": old})
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, 'auth.login_failed', :created_at)"
        ), {"t": str(tid), "created_at": recent})
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        deleted = await run_retention_for_tenant(
            session, tenant_id=str(tid), resource_type="security_events", retention_days=30,
        )
        assert deleted == 1

        # Desvio em relacao ao literal do plano: run_retention_for_tenant faz
        # um commit() interno (para a DELETE ja ficar persistida mesmo se o
        # espelhamento no OpenSearch falhar depois). Esse commit encerra a
        # transacao em que app.current_tenant_id foi setado (set_config com
        # is_local=true, igual ao SET LOCAL -- ver app/database.py::get_db).
        # Sem resetar aqui, a FORCE ROW LEVEL SECURITY de security_events
        # (alembic 0015) bloquearia esta leitura (mesmo padrao documentado
        # em tests/conftest.py sobre nao dar session.refresh() apos commit).
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(text("SELECT created_at FROM security_events WHERE tenant_id = :t"), {"t": str(tid)})).all()
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_retention_never_touches_audit_logs():
    # audit_logs e append-only (triggers da Fase 1 bloqueiam DELETE) --
    # retencao nesta fase so se aplica de fato a security_events.
    async with AsyncSessionLocal() as session:
        deleted = await run_retention_for_tenant(
            session, tenant_id=str(uuid.uuid4()), resource_type="audit_logs", retention_days=30,
        )
        assert deleted == 0
