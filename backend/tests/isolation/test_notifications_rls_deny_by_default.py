# backend/tests/isolation/test_notifications_rls_deny_by_default.py
#
# Task 16 (Milestone M9, linhas 1376-1439 do plano): registra como teste de
# aceite explicito o requisito de design "Isolamento... bloqueante... RLS
# deny-by-default na tabela `notifications`" -- o mesmo padrao ja usado em
# tests/isolation/test_alerts_rls_deny_by_default.py para `alerts`. O
# comportamento ja e garantido pela migracao 0019 (Task 1, `FORCE ROW LEVEL
# SECURITY` + policy deny-by-default em `notifications`); este teste nao
# exige nenhuma implementacao nova.
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_no_notifications_visible_without_tenant_context():
    tid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="NotifRls", slug=f"notifrls-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = Alert(tenant_id=tid, rule_name="auth.login_failed.burst", status="aberto",
                       event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        session.add(Notification(tenant_id=tid, alert_id=alert.id, recipient_email="a@a.com", event_type="criado"))
        await session.commit()

    async with AsyncSessionLocal() as session:
        # Nenhum set_config nesta sessao nova.
        result = await session.execute(text("SELECT count(*) FROM notifications"))
        assert result.scalar() == 0


@pytest.mark.asyncio
async def test_app_role_cannot_disable_rls_on_notifications():
    async with AsyncSessionLocal() as session:
        with pytest.raises(Exception):
            await session.execute(text("ALTER TABLE notifications DISABLE ROW LEVEL SECURITY"))
