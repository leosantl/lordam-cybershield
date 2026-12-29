# backend/tests/integration/test_security_event_model.py
import uuid

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.security_event import SecurityEvent
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_security_event_roundtrip_and_isolation():
    tid_a, tid_b = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name in [(tid_a, "SecA"), (tid_b, "SecB")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        session.add(SecurityEvent(tenant_id=tid_a, event_type="auth.login_failed", ip_address="203.0.113.5"))
        await session.commit()

        # tenant B nunca ve o evento do tenant A, mesmo com uma query sem filtro de tenant_id.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_b)})
        rows = (await session.execute(select(SecurityEvent))).scalars().all()
        assert rows == []

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        rows = (await session.execute(select(SecurityEvent))).scalars().all()
        assert len(rows) == 1
        assert rows[0].event_type == "auth.login_failed"
        assert rows[0].ip_address == "203.0.113.5"
