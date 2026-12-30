# backend/tests/integration/test_notification_service.py
import uuid

import pytest
from sqlalchemy import select, text

from app.core.security import hash_password
from app.database import AsyncSessionLocal
from app.models.rbac import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


async def _create_user_with_role(session, tenant_id, role_name, email):
    role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
    user = User(tenant_id=tenant_id, email=email, password_hash=hash_password("Secret123!"))
    session.add(user)
    await session.flush()
    session.add(UserRole(tenant_id=tenant_id, user_id=user.id, role_id=role.id))
    await session.commit()
    return user


@pytest.mark.asyncio
async def test_list_alert_recipient_emails_includes_admin_and_analista_excludes_cliente():
    from app.services.notification_service import list_alert_recipient_emails

    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="NotifSvc", slug=f"notifsvc-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "administrador", "admin@notifsvc.com")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "analista", "analista@notifsvc.com")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "cliente", "cliente@notifsvc.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        emails = await list_alert_recipient_emails(session)

    assert set(emails) == {"admin@notifsvc.com", "analista@notifsvc.com"}


@pytest.mark.asyncio
async def test_enqueue_notification_creates_one_row_per_recipient():
    from datetime import datetime, timezone

    from app.models.alert import Alert
    from app.models.notification import Notification
    from app.services.notification_service import enqueue_notification

    tid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="NotifSvc2", slug=f"notifsvc2-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "administrador", "admin@notifsvc2.com")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "analista", "analista@notifsvc2.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = Alert(tenant_id=tid, rule_name="auth.login_failed.burst", status="aberto", event_count=5,
                      window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()

        notifications = await enqueue_notification(session, alert=alert, event_type="criado")
        await session.commit()

        assert len(notifications) == 2
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Notification).where(Notification.alert_id == alert.id))).scalars().all()
        assert len(rows) == 2
        assert {r.recipient_email for r in rows} == {"admin@notifsvc2.com", "analista@notifsvc2.com"}
        assert all(r.event_type == "criado" and r.status == "pendente" for r in rows)
