# backend/tests/isolation/test_alerts_rls_deny_by_default.py
#
# Task 15 (Milestone M7, linhas 1302-1365 do plano): registra como teste de
# aceite explicito o requisito de design "RLS deny-by-default na tabela
# `alerts`" -- o mesmo padrao de "SELECT sem filtro de aplicacao retorna
# vazio" ja usado em outras tabelas (ex.: tests/isolation/test_db_cross_tenant.py
# para `users`). O comportamento ja e garantido pela migracao 0017 (Task 1,
# `FORCE ROW LEVEL SECURITY` + policy deny-by-default em `alerts`); este
# teste nao exige nenhuma implementacao nova.
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_no_alerts_visible_without_tenant_context():
    tid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="AlertRls", slug=f"alertrls-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Alert(tenant_id=tid, rule_name="auth.login_failed.burst", status="aberto",
                           event_count=5, window_minutes=10, first_seen=now, last_seen=now))
        await session.commit()

    async with AsyncSessionLocal() as session:
        # Nenhum set_config nesta sessao nova.
        result = await session.execute(text("SELECT count(*) FROM alerts"))
        assert result.scalar() == 0


@pytest.mark.asyncio
async def test_app_role_cannot_disable_rls_on_alerts():
    async with AsyncSessionLocal() as session:
        with pytest.raises(Exception):
            await session.execute(text("ALTER TABLE alerts DISABLE ROW LEVEL SECURITY"))
