import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert


def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/dashboard/summary")
    assert resp.status_code == 403


def test_administrador_sees_summary_with_default_shape(client_tenant_a):
    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["period_hours"] == 24
    assert body["alerts"] == {"aberto": 0, "reconhecido": 0, "resolvido": 0}
    assert body["notifications"] == {"pendente": 0, "enviado": 0, "falhou": 0, "falhou_definitivo": 0}


def test_analista_can_also_see_summary(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/dashboard/summary")
    assert resp.status_code == 200


async def _insert_alert(tenant_id, *, status="aberto"):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status=status,
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.commit()
        return str(alert.id)


@pytest.mark.asyncio
async def test_alert_counts_by_status_within_24h(client_tenant_a, tenant_a):
    await _insert_alert(tenant_a.id, status="aberto")
    await _insert_alert(tenant_a.id, status="aberto")
    await _insert_alert(tenant_a.id, status="resolvido")

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    assert resp.json()["alerts"] == {"aberto": 2, "reconhecido": 0, "resolvido": 1}


@pytest.mark.asyncio
async def test_alert_counts_exclude_alerts_older_than_24h(client_tenant_a, tenant_a):
    old_id = await _insert_alert(tenant_a.id, status="aberto")
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        await session.execute(
            text("UPDATE alerts SET created_at = :old WHERE id = :id"),
            {"old": datetime.now(timezone.utc) - timedelta(hours=25), "id": uuid.UUID(old_id)},
        )
        await session.commit()

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.json()["alerts"] == {"aberto": 0, "reconhecido": 0, "resolvido": 0}


from app.models.notification import Notification


async def _insert_notification(tenant_id, alert_id, *, status="enviado"):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        session.add(Notification(tenant_id=tenant_id, alert_id=uuid.UUID(alert_id), recipient_email="x@x.com",
                                   event_type="criado", status=status))
        await session.commit()


@pytest.mark.asyncio
async def test_notification_counts_by_status_within_24h(client_tenant_a, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    await _insert_notification(tenant_a.id, alert_id, status="enviado")
    await _insert_notification(tenant_a.id, alert_id, status="enviado")
    await _insert_notification(tenant_a.id, alert_id, status="falhou")

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.json()["notifications"] == {"pendente": 0, "enviado": 2, "falhou": 1, "falhou_definitivo": 0}


def test_siem_event_count_within_24h(client_tenant_a, tenant_a):
    from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name

    now = datetime.now(timezone.utc)
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": now.isoformat()})
    get_opensearch_client().indices.refresh(index=_tenant_index_name(str(tenant_a.id)))

    resp = client_tenant_a.get("/v1/dashboard/summary")
    body = resp.json()
    assert body["siem_event_count"] >= 1
    assert body["siem_unavailable"] is False


@pytest.mark.asyncio
async def test_siem_unavailable_degrades_gracefully_keeping_alerts_and_notifications(client_tenant_a, tenant_a, monkeypatch):
    import app.api.v1.dashboard as mod
    from app.services.opensearch_client import OpenSearchUnavailableError

    await _insert_alert(tenant_a.id, status="aberto")

    async def _boom(**kwargs):
        raise OpenSearchUnavailableError("down")

    monkeypatch.setattr(mod, "search_tenant_events", _boom)

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["siem_event_count"] is None
    assert body["siem_unavailable"] is True
    assert body["alerts"] == {"aberto": 1, "reconhecido": 0, "resolvido": 0}
