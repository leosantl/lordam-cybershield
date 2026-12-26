import pytest
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant

@pytest.mark.asyncio
async def test_tenant_table_roundtrip():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme")
        session.add(t)
        await session.commit()
        got = (await session.execute(select(Tenant).where(Tenant.slug == "acme"))).scalar_one()
        assert got.name == "Acme"
        assert got.is_active is True
