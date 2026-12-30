# backend/tests/isolation/test_dashboard_cross_tenant.py
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


async def _insert_alert(tenant_id, *, status="aberto"):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status=status,
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        alert_id = alert.id
        await session.commit()
        return alert_id


async def _insert_notification(tenant_id, alert_id, *, status="enviado"):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        session.add(Notification(tenant_id=tenant_id, alert_id=alert_id, recipient_email="x@x.com",
                                   event_type="criado", status=status))
        await session.commit()


@pytest.mark.asyncio
async def test_tenant_a_never_sees_tenant_bs_dashboard_counts(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    alert_a = await _insert_alert(tenant_a.id, status="aberto")
    alert_b = await _insert_alert(tenant_b.id, status="aberto")
    await _insert_notification(tenant_a.id, alert_a, status="enviado")
    await _insert_notification(tenant_b.id, alert_b, status="enviado")
    await _insert_notification(tenant_b.id, alert_b, status="falhou")

    now_iso = datetime.now(timezone.utc).isoformat()
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": now_iso})
    index_event_sync(str(tenant_b.id), "security", {"event_type": "auth.login_failed", "created_at": now_iso})
    index_event_sync(str(tenant_b.id), "security", {"event_type": "auth.login_failed", "created_at": now_iso})
    client = get_opensearch_client()
    client.indices.refresh(index=_tenant_index_name(str(tenant_a.id)))
    client.indices.refresh(index=_tenant_index_name(str(tenant_b.id)))

    body_a = client_tenant_a.get("/v1/dashboard/summary").json()
    body_b = client_tenant_b.get("/v1/dashboard/summary").json()

    assert body_a["alerts"]["aberto"] == 1
    assert body_a["notifications"] == {"pendente": 0, "enviado": 1, "falhou": 0, "falhou_definitivo": 0}
    assert body_a["siem_event_count"] == 1

    assert body_b["alerts"]["aberto"] == 1
    assert body_b["notifications"] == {"pendente": 0, "enviado": 1, "falhou": 1, "falhou_definitivo": 0}
    assert body_b["siem_event_count"] == 2
