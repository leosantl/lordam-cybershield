import pytest
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.organization import Organization

@pytest.mark.asyncio
async def test_organization_table_roundtrip():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-org-test")
        session.add(t)
        await session.commit()

        o = Organization(name="Acme Org", tenant_id=t.id)
        session.add(o)
        await session.commit()

        got = (await session.execute(select(Organization).where(Organization.name == "Acme Org"))).scalar_one()
        assert got.name == "Acme Org"
        assert got.tenant_id == t.id
