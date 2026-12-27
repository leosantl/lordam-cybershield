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


def is_stale(last_heartbeat_at: datetime, threshold_minutes: int = 5) -> bool:
    return (datetime.now(timezone.utc) - last_heartbeat_at).total_seconds() > threshold_minutes * 60


async def detect_silence_and_alert(db, *, tenant_id: str, agent_name: str, last_heartbeat_at: datetime,
                                    actor_user_id: str = "system") -> bool:
    from app.core.audit import write_audit_event
    if is_stale(last_heartbeat_at):
        await write_audit_event(db, tenant_id=tenant_id, actor_user_id=actor_user_id,
                                  action="agent.silence_detected", resource_type="service_health",
                                  payload={"agent_name": agent_name})
        return True
    return False
