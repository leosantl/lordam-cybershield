import uuid

import pytest
from sqlalchemy import select, text
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.organization import Organization

@pytest.mark.asyncio
async def test_organization_table_roundtrip():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        # RLS exige app.current_tenant_id setado antes de qualquer insert/select
        # em tabela com tenant_id (ou, no caso de `tenants`, antes do insert cujo
        # id precisa bater com o contexto).
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-org-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        o = Organization(name="Acme Org", tenant_id=t.id)
        session.add(o)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        got = (await session.execute(select(Organization).where(Organization.name == "Acme Org"))).scalar_one()
        assert got.name == "Acme Org"
        assert got.tenant_id == t.id
