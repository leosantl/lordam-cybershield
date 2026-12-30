# backend/tests/integration/test_tenant_lookup_service.py
import uuid

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_list_active_tenant_ids_excludes_inactive_tenants():
    from app.services.tenant_lookup_service import list_active_tenant_ids

    tid_active, tid_inactive = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name, active in [(tid_active, "LookupActive", True), (tid_inactive, "LookupInactive", False)]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}", is_active=active))
            await session.commit()

    ids = await list_active_tenant_ids()
    assert str(tid_active) in ids
    assert str(tid_inactive) not in ids
