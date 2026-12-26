import uuid

import pytest
from sqlalchemy import select, text
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant

@pytest.mark.asyncio
async def test_tenant_table_roundtrip():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        # RLS em `tenants` exige que app.current_tenant_id ja bata com o id
        # inserido (WITH CHECK), entao o id precisa ser gerado client-side
        # e o contexto setado antes do insert.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme")
        session.add(t)
        await session.commit()

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        got = (await session.execute(select(Tenant).where(Tenant.slug == "acme"))).scalar_one()
        assert got.name == "Acme"
        assert got.is_active is True
