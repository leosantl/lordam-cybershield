from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.retention_lookup_service import list_retention_policies

# audit_logs e append-only (Fase 1, triggers de bloqueio de UPDATE/DELETE) --
# retencao de fato so se aplica a security_events nesta fase.
_DELETABLE_TABLES = {"security_events"}


async def run_retention_for_tenant(session: AsyncSession, *, tenant_id: str, resource_type: str,
                                     retention_days: int) -> int:
    if resource_type not in _DELETABLE_TABLES:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    # O nome da tabela nao pode ser bind parameter em SQL (so valores, nunca
    # identificadores) -- seguro aqui porque `resource_type` ja passou pelo
    # allowlist `_DELETABLE_TABLES` logo acima, e vem de
    # list_retention_policies() (coluna de uma tabela interna, nunca de
    # entrada de usuario). Sinalizado pelo SAST (regra
    # sql-text-string-interpolation) e revisado: seguro como esta.
    result = await session.execute(
        text(f"DELETE FROM {resource_type} WHERE tenant_id = :t AND created_at < :cutoff"),  # nosemgrep: sql-text-string-interpolation,python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
        {"t": tenant_id, "cutoff": cutoff},
    )
    await session.commit()
    deleted = result.rowcount or 0
    if deleted:
        from app.services.opensearch_client import delete_events_older_than
        await delete_events_older_than(tenant_id, cutoff)
    return deleted


async def run_retention_for_all_tenants(session: AsyncSession) -> int:
    # Fix: a descoberta de politicas NAO pode usar `session` (role lordam_app,
    # sem BYPASSRLS) -- retention_policies tem FORCE ROW LEVEL SECURITY e,
    # neste ponto, app.current_tenant_id ainda nao e conhecido (e justamente
    # o que esta consulta precisa descobrir). Ver
    # app/services/retention_lookup_service.py e
    # alembic/versions/0016_retention_lookup_role.py.
    policies = await list_retention_policies(_DELETABLE_TABLES)
    total = 0
    for tenant_id, resource_type, retention_days in policies:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id}
        )
        total += await run_retention_for_tenant(
            session, tenant_id=tenant_id, resource_type=resource_type,
            retention_days=retention_days,
        )
    return total
