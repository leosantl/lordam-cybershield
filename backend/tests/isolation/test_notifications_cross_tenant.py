# backend/tests/isolation/test_notifications_cross_tenant.py
#
# Task 17 (Milestone M9, linhas 1443-1508 do plano): teste de aceite
# bloqueante de isolamento -- tenant A nunca ve `last_notification_status`
# nem notifications de tenant B, via API (GET /v1/alerts) ou via consulta
# direta ao banco dentro do contexto de tenant da sessao. O comportamento
# ja e garantido pelas Tasks 1/15 (RLS deny-by-default na tabela
# `notifications` + `_latest_notification_status_by_alert` dentro do
# contexto de tenant da sessao); este teste nao exige nenhuma
# implementacao nova.
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification


async def _insert_alert_with_notification(tenant_id, *, status="enviado"):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status="aberto",
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        session.add(Notification(tenant_id=tenant_id, alert_id=alert.id, recipient_email="x@x.com",
                                   event_type="criado", status=status))
        await session.commit()
        return str(alert.id)


@pytest.mark.asyncio
async def test_tenant_a_never_sees_tenant_bs_alert_or_notification_status(client_tenant_a, client_tenant_b,
                                                                            tenant_a, tenant_b):
    await _insert_alert_with_notification(tenant_a.id, status="falhou")
    alert_id_b = await _insert_alert_with_notification(tenant_b.id, status="enviado")

    body_a = client_tenant_a.get("/v1/alerts").json()
    assert all(a["id"] != alert_id_b for a in body_a["items"])


@pytest.mark.asyncio
async def test_tenant_a_db_query_never_returns_tenant_bs_notifications(client_tenant_a, tenant_a, tenant_b):
    from sqlalchemy import select
    await _insert_alert_with_notification(tenant_b.id, status="enviado")

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        rows = (await session.execute(select(Notification))).scalars().all()
    assert all(r.tenant_id != tenant_b.id for r in rows)
