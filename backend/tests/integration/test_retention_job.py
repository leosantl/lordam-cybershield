import uuid
import uuid as uuid_mod
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.jobs.retention_job import run_retention_for_tenant, run_retention_for_all_tenants
from app.models.retention import RetentionPolicy
from app.models.tenant import Tenant
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name, delete_events_older_than


@pytest.mark.asyncio
async def test_run_retention_for_all_tenants_actually_deletes_expired_rows():
    # Bug pre-existente encontrado ao planejar a Fase 3: esta funcao fazia
    # `select(RetentionPolicy)` na sessao comum da aplicacao (role
    # lordam_app, sem BYPASSRLS) ANTES de app.current_tenant_id estar
    # setado. Como retention_policies tem FORCE ROW LEVEL SECURITY (0011),
    # essa consulta sempre retornava 0 linhas -- o job de retencao nunca
    # encontrava nenhuma politica e nunca apagava nada, silenciosamente,
    # desde o merge da Fase 2. Este e o teste ponta-a-ponta que faltava
    # (so run_retention_for_tenant, por-tenant, tinha cobertura direta).
    tid = uuid.uuid4()
    old = datetime.now(timezone.utc) - timedelta(days=100)

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="RetentionAll", slug=f"retention-all-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(RetentionPolicy(tenant_id=tid, resource_type="security_events", retention_days=30))
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, 'auth.login_failed', :created_at)"
        ), {"t": str(tid), "created_at": old})
        await session.commit()

    # Sessao nova, SEM nenhum app.current_tenant_id setado -- exatamente
    # como o scheduler chama esta funcao de verdade (_run_retention_job,
    # app/jobs/scheduler.py): a funcao precisa descobrir sozinha quais
    # tenants/politicas existem.
    async with AsyncSessionLocal() as session:
        total_deleted = await run_retention_for_all_tenants(session)
        assert total_deleted == 1

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(text("SELECT created_at FROM security_events WHERE tenant_id = :t"), {"t": str(tid)})).all()
        assert len(rows) == 0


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


@pytest.mark.asyncio
async def test_delete_events_older_than_removes_only_old_documents():
    tenant_id = f"retention-os-{uuid_mod.uuid4()}"
    client = get_opensearch_client()
    index_event_sync(tenant_id, "security", {"event_type": "auth.login_failed", "created_at": "2020-01-01T00:00:00Z"})
    index_event_sync(tenant_id, "security", {"event_type": "auth.login_failed", "created_at": datetime.now(timezone.utc).isoformat()})
    client.indices.refresh(index=_tenant_index_name(tenant_id))

    cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc)
    await delete_events_older_than(tenant_id, cutoff)
    client.indices.refresh(index=_tenant_index_name(tenant_id))

    result = client.search(index=_tenant_index_name(tenant_id), body={"query": {"match_all": {}}})
    assert result["hits"]["total"]["value"] == 1
