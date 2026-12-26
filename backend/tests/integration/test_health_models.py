from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.health import AgentVersion, ServiceHealth


@pytest.mark.asyncio
async def test_agent_version_table_roundtrip():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-agent-version-test")
        session.add(t)
        await session.commit()

        av = AgentVersion(tenant_id=t.id, agent_name="edr-agent", version="1.2.3")
        session.add(av)
        await session.commit()

        got = (
            await session.execute(
                select(AgentVersion).where(AgentVersion.tenant_id == t.id)
            )
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.agent_name == "edr-agent"
        assert got.version == "1.2.3"


@pytest.mark.asyncio
async def test_service_health_table_roundtrip_default_status():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-service-health-default-test")
        session.add(t)
        await session.commit()

        now = datetime.now(timezone.utc)
        sh = ServiceHealth(tenant_id=t.id, agent_name="edr-agent", last_heartbeat_at=now)
        session.add(sh)
        await session.commit()

        got = (
            await session.execute(
                select(ServiceHealth).where(ServiceHealth.tenant_id == t.id)
            )
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.agent_name == "edr-agent"
        assert got.status == "UNKNOWN"
        assert got.last_heartbeat_at == now


@pytest.mark.asyncio
async def test_service_health_table_roundtrip_explicit_status():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-service-health-explicit-test")
        session.add(t)
        await session.commit()

        now = datetime.now(timezone.utc)
        sh = ServiceHealth(
            tenant_id=t.id,
            agent_name="edr-agent",
            status="HEALTHY",
            last_heartbeat_at=now,
        )
        session.add(sh)
        await session.commit()

        got = (
            await session.execute(
                select(ServiceHealth).where(ServiceHealth.tenant_id == t.id)
            )
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.agent_name == "edr-agent"
        assert got.status == "HEALTHY"
        assert got.last_heartbeat_at == now
