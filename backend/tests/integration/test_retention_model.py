import uuid

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.retention import RetentionPolicy


@pytest.mark.asyncio
async def test_retention_policy_table_roundtrip():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-retention-policy-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rp = RetentionPolicy(tenant_id=t.id, resource_type="audit_logs", retention_days=365)
        session.add(rp)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        got = (
            await session.execute(
                select(RetentionPolicy).where(RetentionPolicy.tenant_id == t.id)
            )
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.resource_type == "audit_logs"
        assert got.retention_days == 365
