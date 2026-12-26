import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal
from app.core.audit import write_audit_event


@pytest.mark.asyncio
async def test_write_audit_event_persists_row(tenant_a, tenant_a_user):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        await write_audit_event(session, tenant_id=str(tenant_a.id), actor_user_id=str(tenant_a_user.id),
                                 action="user.create", resource_type="user", resource_id=str(tenant_a_user.id))
        await session.commit()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        row = (await session.execute(text("SELECT action FROM audit_logs WHERE tenant_id = :t"), {"t": str(tenant_a.id)})).first()
        assert row.action == "user.create"
