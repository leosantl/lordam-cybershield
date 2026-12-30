# backend/tests/integration/test_alerts_endpoint.py
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert


async def _insert_alert(tenant_id, *, rule_name="auth.login_failed.burst", status="aberto", event_count=5):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name=rule_name, status=status,
                      event_count=event_count, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.commit()
        return str(alert.id)


def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/alerts")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_sees_own_tenant_alerts(client_tenant_a, tenant_a):
    await _insert_alert(tenant_a.id)

    resp = client_tenant_a.get("/v1/alerts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert any(a["rule_name"] == "auth.login_failed.burst" for a in body["items"])


@pytest.mark.asyncio
async def test_analista_can_also_list_alerts(client_tenant_a_as_analista, tenant_a):
    await _insert_alert(tenant_a.id)
    resp = client_tenant_a_as_analista.get("/v1/alerts")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_administrador_can_acknowledge_and_resolve_own_tenant_alert(client_tenant_a, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)

    ack_resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "reconhecido"

    resolve_resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "resolvido"})
    assert resolve_resp.status_code == 200
    body = resolve_resp.json()
    assert body["status"] == "resolvido"
    assert body["resolved_at"] is not None
    assert body["resolved_by"] is not None


@pytest.mark.asyncio
async def test_analista_can_also_update_alert_status(client_tenant_a_as_analista, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    resp = client_tenant_a_as_analista.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_cliente_cannot_update_alert_status(client_tenant_a_as_cliente, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    resp = client_tenant_a_as_cliente.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_updating_another_tenants_alert_returns_404_not_403(client_tenant_a, client_tenant_b, tenant_b):
    alert_id = await _insert_alert(tenant_b.id)
    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_patch_enqueues_notification_when_status_actually_changes(client_tenant_a, tenant_a):
    from sqlalchemy import select as _select
    from app.models.notification import Notification

    alert_id = await _insert_alert(tenant_a.id)

    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 200

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        rows = (await session.execute(
            _select(Notification).where(Notification.alert_id == uuid.UUID(alert_id))
        )).scalars().all()
    assert len(rows) == 1
    assert rows[0].event_type == "reconhecido"


@pytest.mark.asyncio
async def test_patch_does_not_enqueue_notification_when_status_does_not_change(client_tenant_a, tenant_a):
    from sqlalchemy import select as _select
    from app.models.notification import Notification

    alert_id = await _insert_alert(tenant_a.id, status="reconhecido")

    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 200

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        rows = (await session.execute(
            _select(Notification).where(Notification.alert_id == uuid.UUID(alert_id))
        )).scalars().all()
    assert len(rows) == 0


@pytest.mark.asyncio
async def test_list_alerts_includes_most_recent_notification_status(client_tenant_a, tenant_a):
    from datetime import timedelta
    from app.models.notification import Notification

    alert_id = await _insert_alert(tenant_a.id)
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        session.add(Notification(tenant_id=tenant_a.id, alert_id=uuid.UUID(alert_id), recipient_email="a@a.com",
                                   event_type="criado", status="pendente", created_at=now - timedelta(minutes=5)))
        await session.commit()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        session.add(Notification(tenant_id=tenant_a.id, alert_id=uuid.UUID(alert_id), recipient_email="a@a.com",
                                   event_type="criado", status="enviado", created_at=now))
        await session.commit()

    resp = client_tenant_a.get("/v1/alerts")
    body = resp.json()
    alert = next(a for a in body["items"] if a["id"] == alert_id)
    assert alert["last_notification_status"] == "enviado"


@pytest.mark.asyncio
async def test_list_alerts_last_notification_status_is_null_without_notifications(client_tenant_a, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    resp = client_tenant_a.get("/v1/alerts")
    body = resp.json()
    alert = next(a for a in body["items"] if a["id"] == alert_id)
    assert alert["last_notification_status"] is None
