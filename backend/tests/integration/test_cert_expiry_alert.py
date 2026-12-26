import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from app.database import AsyncSessionLocal
from app.services.cert_service import check_certificate_expiry_and_alert

@pytest.mark.asyncio
async def test_alert_generated_when_cert_expires_soon(tenant_a, tenant_a_user):
    not_after = datetime.now(timezone.utc) + timedelta(days=10)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        await check_certificate_expiry_and_alert(session, tenant_id=str(tenant_a.id),
                                                   actor_user_id=str(tenant_a_user.id),
                                                   common_name="x.local", not_valid_after=not_after)
        await session.commit()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        row = (await session.execute(text(
            "SELECT action FROM audit_logs WHERE tenant_id = :t AND action = 'certificate.expiry_warning'"
        ), {"t": str(tenant_a.id)})).first()
        assert row is not None


@pytest.mark.asyncio
async def test_no_alert_when_cert_not_expiring_soon(tenant_a, tenant_a_user):
    not_after = datetime.now(timezone.utc) + timedelta(days=90)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        alerted = await check_certificate_expiry_and_alert(session, tenant_id=str(tenant_a.id),
                                                              actor_user_id=str(tenant_a_user.id),
                                                              common_name="x.local", not_valid_after=not_after)
        await session.commit()
        assert alerted is False

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        row = (await session.execute(text(
            "SELECT action FROM audit_logs WHERE tenant_id = :t AND action = 'certificate.expiry_warning'"
        ), {"t": str(tenant_a.id)})).first()
        assert row is None


@pytest.mark.asyncio
async def test_alert_boundary_at_exactly_threshold_days(tenant_a, tenant_a_user):
    # +1 minuto de folga alem dos 30 dias para garantir que o tempo gasto
    # entre este calculo e o `datetime.now()` dentro da funcao (poucos ms)
    # nao derrube days_left para 29 por truncamento de timedelta.days.
    not_after = datetime.now(timezone.utc) + timedelta(days=30, minutes=1)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        alerted = await check_certificate_expiry_and_alert(session, tenant_id=str(tenant_a.id),
                                                              actor_user_id=str(tenant_a_user.id),
                                                              common_name="x.local", not_valid_after=not_after)
        await session.commit()
        assert alerted is True


@pytest.mark.asyncio
async def test_no_alert_boundary_just_over_threshold_days(tenant_a, tenant_a_user):
    # Mesma folga de 1 minuto que em test_alert_boundary_at_exactly_threshold_days,
    # agora para garantir days_left=31 (e nao 30) com seguranca.
    not_after = datetime.now(timezone.utc) + timedelta(days=31, minutes=1)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        alerted = await check_certificate_expiry_and_alert(session, tenant_id=str(tenant_a.id),
                                                              actor_user_id=str(tenant_a_user.id),
                                                              common_name="x.local", not_valid_after=not_after)
        await session.commit()
        assert alerted is False
