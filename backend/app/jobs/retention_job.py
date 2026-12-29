from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.retention import RetentionPolicy

# audit_logs e append-only (Fase 1, triggers de bloqueio de UPDATE/DELETE) --
# retencao de fato so se aplica a security_events nesta fase.
_DELETABLE_TABLES = {"security_events"}


async def run_retention_for_tenant(session: AsyncSession, *, tenant_id: str, resource_type: str,
                                     retention_days: int) -> int:
    if resource_type not in _DELETABLE_TABLES:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    result = await session.execute(
        text(f"DELETE FROM {resource_type} WHERE tenant_id = :t AND created_at < :cutoff"),
        {"t": tenant_id, "cutoff": cutoff},
    )
    await session.commit()
    deleted = result.rowcount or 0
    if deleted:
        from app.services.opensearch_client import delete_events_older_than
        await delete_events_older_than(tenant_id, cutoff)
    return deleted


async def run_retention_for_all_tenants(session: AsyncSession) -> int:
    policies = (await session.execute(
        select(RetentionPolicy).where(RetentionPolicy.resource_type.in_(_DELETABLE_TABLES))
    )).scalars().all()
    total = 0
    for policy in policies:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(policy.tenant_id)}
        )
        total += await run_retention_for_tenant(
            session, tenant_id=str(policy.tenant_id), resource_type=policy.resource_type,
            retention_days=policy.retention_days,
        )
    return total
