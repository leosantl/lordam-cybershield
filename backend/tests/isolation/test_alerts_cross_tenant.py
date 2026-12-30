# backend/tests/isolation/test_alerts_cross_tenant.py
#
# Task 16 (Milestone M7, linhas 1366-1429 do plano): teste de aceite
# bloqueante de isolamento via API -- GET /v1/alerts de um tenant nunca
# retorna alertas de outro tenant, e PATCH /v1/alerts/{id} de um alerta de
# outro tenant responde 404 (nunca 403, para nao vazar a existencia do
# alerta). O comportamento ja e garantido pelas Tasks 13/14 (RLS na tabela
# `alerts` + filtro explicito por tenant_id no endpoint); este teste nao
# exige nenhuma implementacao nova.
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert


async def _insert_alert(tenant_id):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status="aberto",
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.commit()
        return str(alert.id)


@pytest.mark.asyncio
async def test_tenant_a_never_sees_tenant_b_alerts(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    await _insert_alert(tenant_a.id)
    await _insert_alert(tenant_b.id)

    ids_a = [a["id"] for a in client_tenant_a.get("/v1/alerts").json()["items"]]
    ids_b = [a["id"] for a in client_tenant_b.get("/v1/alerts").json()["items"]]

    assert set(ids_a).isdisjoint(set(ids_b))


@pytest.mark.asyncio
async def test_tenant_a_cannot_acknowledge_tenant_bs_alert(client_tenant_a, tenant_b):
    alert_id = await _insert_alert(tenant_b.id)
    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 404
