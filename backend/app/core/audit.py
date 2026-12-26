# backend/app/core/audit.py
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

async def write_audit_event(session: AsyncSession, *, tenant_id: str, actor_user_id: str, action: str,
                             resource_type: str | None = None, resource_id: str | None = None,
                             payload: dict | None = None) -> None:
    # `prev_hash`/`hash` sao sempre calculados pelo trigger de banco (ver
    # modelo AuditLog / migracao de audit_logs, Task 22): a aplicacao nunca
    # os define, eliminando a possibilidade de forjar a cadeia pela camada
    # de aplicacao.
    await session.execute(text("""
        INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, resource_type, resource_id, payload, created_at)
        VALUES (gen_random_uuid(), :tenant_id, :actor_user_id, :action, :resource_type, :resource_id, :payload, :created_at)
    """), {
        "tenant_id": tenant_id, "actor_user_id": actor_user_id, "action": action,
        "resource_type": resource_type, "resource_id": resource_id,
        "payload": payload, "created_at": datetime.now(timezone.utc),
    })
