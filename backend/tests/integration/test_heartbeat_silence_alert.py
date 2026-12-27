# Adicao local, alem do escopo literal da Task 57 (que so pede testes
# unitarios para `is_stale`): `detect_silence_and_alert` e assincrona e usa
# DB/audit log, e ficaria sem nenhum teste cobrindo seu efeito real (grava
# evento de auditoria quando ha silencio). Segue o padrao ja usado em
# test_write_audit_event.py (Task 45) para escrever/ler via AsyncSessionLocal
# com RLS.
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.services.heartbeat_service import detect_silence_and_alert


@pytest.mark.asyncio
async def test_detect_silence_and_alert_writes_audit_event_when_stale(tenant_a, tenant_a_user):
    stale_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        alerted = await detect_silence_and_alert(
            session, tenant_id=str(tenant_a.id), agent_name="collector-1",
            last_heartbeat_at=stale_at, actor_user_id=str(tenant_a_user.id),
        )
        await session.commit()
        assert alerted is True

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        row = (await session.execute(
            text("SELECT action FROM audit_logs WHERE tenant_id = :t AND action = 'agent.silence_detected'"),
            {"t": str(tenant_a.id)},
        )).first()
        assert row is not None


@pytest.mark.asyncio
async def test_detect_silence_and_alert_no_audit_event_when_not_stale(tenant_a, tenant_a_user):
    recent = datetime.now(timezone.utc) - timedelta(minutes=1)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        alerted = await detect_silence_and_alert(
            session, tenant_id=str(tenant_a.id), agent_name="collector-1",
            last_heartbeat_at=recent, actor_user_id=str(tenant_a_user.id),
        )
        await session.commit()
        assert alerted is False

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        row = (await session.execute(
            text("SELECT action FROM audit_logs WHERE tenant_id = :t AND action = 'agent.silence_detected'"),
            {"t": str(tenant_a.id)},
        )).first()
        assert row is None
