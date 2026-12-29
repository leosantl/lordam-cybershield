import json
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def write_security_event(session: AsyncSession, *, tenant_id: str, event_type: str,
                                 ip_address: str | None = None, detail: dict | None = None) -> None:
    # Mesmo padrao de app/core/audit.py::write_audit_event para o bind de
    # JSONB via text() (CAST(:detail AS jsonb) -- asyncpg nao adapta dict
    # Python para jsonb fora do ORM). `detail` nunca deve conter senha,
    # codigo MFA, token JWT ou chave de API em texto puro.
    await session.execute(text("""
        INSERT INTO security_events (id, tenant_id, event_type, detail, ip_address, created_at)
        VALUES (gen_random_uuid(), :tenant_id, :event_type, CAST(:detail AS jsonb), :ip_address, :created_at)
    """), {
        "tenant_id": tenant_id, "event_type": event_type,
        "detail": json.dumps(detail) if detail is not None else None,
        "ip_address": ip_address,
        "created_at": datetime.now(timezone.utc),
    })
