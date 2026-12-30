import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification
from app.models.tenant import Tenant


async def _create_tenant(session, name="NotifDisp"):
    tid = uuid.uuid4()
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
    session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
    await session.commit()
    return tid


async def _create_alert(session, tenant_id, rule_name="auth.login_failed.burst"):
    now = datetime.now(timezone.utc)
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
    alert = Alert(tenant_id=tenant_id, rule_name=rule_name, status="aberto", event_count=5,
                  window_minutes=10, first_seen=now, last_seen=now)
    session.add(alert)
    await session.commit()
    return alert.id


async def _create_notification(session, tenant_id, alert_id, *, status="pendente", retry_count=0,
                                 last_attempt_at=None, event_type="criado"):
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
    notif = Notification(tenant_id=tenant_id, alert_id=alert_id, recipient_email="dest@example.com",
                          event_type=event_type, status=status, retry_count=retry_count,
                          last_attempt_at=last_attempt_at)
    session.add(notif)
    await session.commit()
    return notif.id


@pytest.mark.asyncio
async def test_dispatch_marks_notification_as_sent_on_success(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp1")
        alert_id = await _create_alert(session, tid)
        notif_id = await _create_notification(session, tid, alert_id)

        send_mock = Mock()
        monkeypatch.setattr(mod, "send_email", send_mock)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        send_mock.assert_called_once()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.status == "enviado"
        assert row.last_attempt_at is not None


@pytest.mark.asyncio
async def test_dispatch_increments_retry_and_marks_falhou_on_failure(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp2")
        alert_id = await _create_alert(session, tid)
        notif_id = await _create_notification(session, tid, alert_id)

        def _boom(**kwargs):
            raise RuntimeError("smtp indisponivel")
        monkeypatch.setattr(mod, "send_email", _boom)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.status == "falhou"
        assert row.retry_count == 1
        assert row.last_attempt_at is not None


@pytest.mark.asyncio
async def test_dispatch_marks_falhou_definitivo_after_third_failure(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp3")
        alert_id = await _create_alert(session, tid)
        past = datetime.now(timezone.utc) - timedelta(minutes=10)
        notif_id = await _create_notification(session, tid, alert_id, status="falhou", retry_count=2,
                                                last_attempt_at=past)

        def _boom(**kwargs):
            raise RuntimeError("smtp indisponivel")
        monkeypatch.setattr(mod, "send_email", _boom)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.status == "falhou_definitivo"
        assert row.retry_count == 3

        # Nova rodada do job: a notificacao falhou_definitivo nunca mais e
        # tentada (retry_count < 3 ja a exclui da query).
        send_mock_2 = Mock()
        monkeypatch.setattr(mod, "send_email", send_mock_2)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        send_mock_2.assert_not_called()


@pytest.mark.asyncio
async def test_dispatch_skips_notification_retried_too_recently(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp4")
        alert_id = await _create_alert(session, tid)
        recent = datetime.now(timezone.utc) - timedelta(minutes=1)
        notif_id = await _create_notification(session, tid, alert_id, status="falhou", retry_count=1,
                                                last_attempt_at=recent)

        send_mock = Mock()
        monkeypatch.setattr(mod, "send_email", send_mock)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        send_mock.assert_not_called()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.retry_count == 1  # inalterado -- ainda dentro da janela de 5 minutos


@pytest.mark.asyncio
async def test_run_notification_dispatch_for_all_tenants_continues_after_one_tenant_fails(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid_fail = await _create_tenant(session, "NotifAllFail")
        tid_ok = await _create_tenant(session, "NotifAllOk")
        alert_fail = await _create_alert(session, tid_fail)
        alert_ok = await _create_alert(session, tid_ok)
        notif_fail_id = await _create_notification(session, tid_fail, alert_fail)
        notif_ok_id = await _create_notification(session, tid_ok, alert_ok)

    monkeypatch.setattr(mod, "send_email", Mock())

    original = mod.dispatch_pending_notifications_for_tenant

    async def _boom(session, *, tenant_id):
        if tenant_id == str(tid_fail):
            raise RuntimeError("falha simulada")
        return await original(session, tenant_id=tenant_id)

    monkeypatch.setattr(mod, "dispatch_pending_notifications_for_tenant", _boom)

    async with AsyncSessionLocal() as session:
        await mod.run_notification_dispatch_for_all_tenants(session)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_ok)})
        row_ok = (await session.execute(select(Notification).where(Notification.id == notif_ok_id))).scalar_one()
        assert row_ok.status == "enviado"
