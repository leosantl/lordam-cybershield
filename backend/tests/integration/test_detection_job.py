import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.core.detection_rules import DetectionRule
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant

_RULE = DetectionRule(rule_name="auth.login_failed.burst", event_type="auth.login_failed", threshold=5, window_minutes=10)


async def _create_tenant(session, name="Det"):
    tid = uuid.uuid4()
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
    session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
    await session.commit()
    return tid


async def _insert_events(session, tenant_id, event_type, count):
    now = datetime.now(timezone.utc)
    for _ in range(count):
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, :e, :created_at)"
        ), {"t": tenant_id, "e": event_type, "created_at": now})
    await session.commit()


@pytest.mark.asyncio
async def test_creates_alert_when_threshold_is_exceeded():
    from app.jobs.detection_job import evaluate_rule_for_tenant

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det1")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert alert is not None
        assert alert.status == "aberto"
        assert alert.event_count == 5
        assert alert.rule_name == "auth.login_failed.burst"


@pytest.mark.asyncio
async def test_does_not_create_alert_below_threshold():
    from app.jobs.detection_job import evaluate_rule_for_tenant

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det2")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 4)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)

        assert alert is None


@pytest.mark.asyncio
async def test_does_not_duplicate_alert_while_open():
    from sqlalchemy import select
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det3")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 2)  # total agora 7
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        second = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert second.id == first.id
        assert second.event_count == 7

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Alert).where(Alert.tenant_id == tid))).scalars().all()
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_creates_new_alert_after_previous_is_resolved():
    from sqlalchemy import select
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det4")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first_row = (await session.execute(select(Alert).where(Alert.id == first.id))).scalar_one()
        first_row.status = "resolvido"
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        second = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert second.id != first.id
        assert second.status == "aberto"


@pytest.mark.asyncio
async def test_run_detection_for_tenant_evaluates_all_fixed_rules():
    from sqlalchemy import select
    from app.jobs.detection_job import run_detection_for_tenant
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det5")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.mfa_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.api_key_invalid", 2)  # abaixo do limiar

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await run_detection_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Alert).where(Alert.tenant_id == tid))).scalars().all()
        rule_names = {r.rule_name for r in rows}
        assert rule_names == {"auth.login_failed.burst", "auth.mfa_failed.burst"}


@pytest.mark.asyncio
async def test_run_detection_for_all_tenants_creates_alerts_for_active_tenants_only():
    from sqlalchemy import select
    from app.jobs.detection_job import run_detection_for_all_tenants
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid_active, tid_inactive = uuid.uuid4(), uuid.uuid4()
        for tid, name, active in [(tid_active, "DetAllA", True), (tid_inactive, "DetAllB", False)]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}", is_active=active))
            await session.commit()

        for tid in (tid_active, tid_inactive):
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            await _insert_events(session, str(tid), "auth.login_failed", 5)

    async with AsyncSessionLocal() as session:
        await run_detection_for_all_tenants(session)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_active)})
        active_alerts = (await session.execute(select(Alert).where(Alert.tenant_id == tid_active))).scalars().all()
        assert len(active_alerts) == 1

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_inactive)})
        inactive_alerts = (await session.execute(select(Alert).where(Alert.tenant_id == tid_inactive))).scalars().all()
        assert len(inactive_alerts) == 0


async def _create_recipient(session, tenant_id, role_name, email):
    from sqlalchemy import select as _select
    from app.core.security import hash_password
    from app.models.rbac import Role
    from app.models.user import User
    from app.models.user_role import UserRole

    role = (await session.execute(_select(Role).where(Role.name == role_name))).scalar_one()
    user = User(tenant_id=tenant_id, email=email, password_hash=hash_password("Secret123!"))
    session.add(user)
    await session.flush()
    session.add(UserRole(tenant_id=tenant_id, user_id=user.id, role_id=role.id))
    await session.commit()


@pytest.mark.asyncio
async def test_creates_notification_when_new_alert_is_created():
    from sqlalchemy import select
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.notification import Notification

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "DetNotif1")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_recipient(session, tid, "administrador", "admin@detnotif1.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Notification).where(Notification.alert_id == alert.id))).scalars().all()
        assert len(rows) == 1
        assert rows[0].recipient_email == "admin@detnotif1.com"
        assert rows[0].event_type == "criado"


@pytest.mark.asyncio
async def test_does_not_enqueue_notification_on_dedup_update():
    from sqlalchemy import select
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.notification import Notification

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "DetNotif2")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_recipient(session, tid, "administrador", "admin@detnotif2.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 2)  # total agora 7, mesmo alerta aberto
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        second = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert second.id == first.id
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Notification).where(Notification.alert_id == first.id))).scalars().all()
        assert len(rows) == 1  # nao duplicou na atualizacao de dedup


@pytest.mark.asyncio
async def test_run_detection_for_all_tenants_continues_after_one_tenant_fails(monkeypatch):
    import app.jobs.detection_job as mod

    async with AsyncSessionLocal() as session:
        tid_fail, tid_ok = uuid.uuid4(), uuid.uuid4()
        for tid, name in [(tid_fail, "DetFail"), (tid_ok, "DetOk")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        for tid in (tid_fail, tid_ok):
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            await _insert_events(session, str(tid), "auth.login_failed", 5)

    original = mod.run_detection_for_tenant

    async def _boom(session, *, tenant_id):
        if tenant_id == str(tid_fail):
            raise RuntimeError("falha simulada")
        return await original(session, tenant_id=tenant_id)

    monkeypatch.setattr(mod, "run_detection_for_tenant", _boom)

    async with AsyncSessionLocal() as session:
        await mod.run_detection_for_all_tenants(session)

        from sqlalchemy import select
        from app.models.alert import Alert

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_ok)})
        ok_alerts = (await session.execute(select(Alert).where(Alert.tenant_id == tid_ok))).scalars().all()
        assert len(ok_alerts) == 1
