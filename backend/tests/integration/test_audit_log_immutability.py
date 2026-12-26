import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest_asyncio.fixture
async def tenant_a():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        # RLS (Task 23) exige app.current_tenant_id == id antes do insert em `tenants`.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Tenant A", slug=f"tenant-a-audit-log-test-{tid}")
        session.add(t)
        await session.commit()
        yield t


@pytest.mark.asyncio
async def test_audit_log_hash_chain_and_immutability(tenant_a):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        await session.execute(text(
            "INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, resource_type, created_at) "
            "VALUES (gen_random_uuid(), :t, gen_random_uuid(), 'tenant.create', 'tenant', now())"
        ), {"t": str(tenant_a.id)})
        await session.commit()

        # `set_config(..., true)` e equivalente a SET LOCAL: vale apenas para a
        # transacao em que foi chamado. O commit acima encerrou aquela
        # transacao, entao o contexto precisa ser reconfigurado antes de cada
        # novo bloco de comandos.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        row = (await session.execute(text(
            "SELECT hash, prev_hash FROM audit_logs WHERE tenant_id = :t ORDER BY created_at DESC LIMIT 1"
        ), {"t": str(tenant_a.id)})).one()
        assert row.hash is not None and len(row.hash) == 64
        assert row.prev_hash == "0" * 64  # primeiro registro da cadeia deste tenant

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        with pytest.raises(DBAPIError):
            await session.execute(text("UPDATE audit_logs SET action = 'tampered' WHERE tenant_id = :t"), {"t": str(tenant_a.id)})
            await session.commit()
        await session.rollback()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        with pytest.raises(DBAPIError):
            await session.execute(text("DELETE FROM audit_logs WHERE tenant_id = :t"), {"t": str(tenant_a.id)})
            await session.commit()
