import pytest
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.retention import RetentionPolicy


@pytest.mark.asyncio
async def test_retention_policy_table_roundtrip():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-retention-policy-test")
        session.add(t)
        await session.commit()

        rp = RetentionPolicy(tenant_id=t.id, resource_type="audit_logs", retention_days=365)
        session.add(rp)
        await session.commit()

        got = (
            await session.execute(
                select(RetentionPolicy).where(RetentionPolicy.tenant_id == t.id)
            )
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.resource_type == "audit_logs"
        assert got.retention_days == 365
