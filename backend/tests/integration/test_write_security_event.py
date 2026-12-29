import uuid

import pytest
from sqlalchemy import text

from app.core.security_events import write_security_event
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_write_security_event_persists_row_with_detail():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="SecWrite", slug=f"secwrite-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await write_security_event(
            session, tenant_id=str(tid), event_type="auth.mfa_failed",
            ip_address="203.0.113.9", detail={"attempt": 1},
        )
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(
            text("SELECT event_type, ip_address, detail FROM security_events WHERE tenant_id = :t"), {"t": str(tid)}
        )).one()
        assert row.event_type == "auth.mfa_failed"
        assert row.ip_address == "203.0.113.9"
        assert row.detail == {"attempt": 1}
