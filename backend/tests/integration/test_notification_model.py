import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_notification_roundtrip_and_isolation():
    from app.models.notification import Notification

    tid_a, tid_b = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name in [(tid_a, "NotifA"), (tid_b, "NotifB")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        now = datetime.now(timezone.utc)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        alert = Alert(tenant_id=tid_a, rule_name="auth.login_failed.burst", status="aberto",
                       event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        session.add(Notification(tenant_id=tid_a, alert_id=alert.id, recipient_email="admin@a.com",
                                   event_type="criado"))
        await session.commit()

        # tenant B nunca ve a notificacao do tenant A, mesmo com uma query sem filtro de tenant_id.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_b)})
        rows = (await session.execute(select(Notification))).scalars().all()
        assert rows == []

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        rows = (await session.execute(select(Notification))).scalars().all()
        assert len(rows) == 1
        assert rows[0].recipient_email == "admin@a.com"
        assert rows[0].event_type == "criado"
        assert rows[0].status == "pendente"
        assert rows[0].retry_count == 0
        assert rows[0].last_attempt_at is None
