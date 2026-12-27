# backend/app/services/heartbeat_service.py
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.health import ServiceHealth, AgentVersion

async def register_heartbeat(db: AsyncSession, *, tenant_id: str, agent_name: str, version: str) -> ServiceHealth:
    now = datetime.now(timezone.utc)
    row = (await db.execute(select(ServiceHealth).where(ServiceHealth.agent_name == agent_name))).scalar_one_or_none()
    if row is None:
        row = ServiceHealth(tenant_id=tenant_id, agent_name=agent_name, status="OK", last_heartbeat_at=now)
        db.add(row)
    else:
        row.status = "OK"
        row.last_heartbeat_at = now
    db.add(AgentVersion(tenant_id=tenant_id, agent_name=agent_name, version=version))
    await db.flush()
    return row
