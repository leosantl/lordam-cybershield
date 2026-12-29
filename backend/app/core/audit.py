# backend/app/core/audit.py
import json
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.opensearch_client import fire_and_forget_index

async def write_audit_event(session: AsyncSession, *, tenant_id: str, actor_user_id: str, action: str,
                             resource_type: str | None = None, resource_id: str | None = None,
                             payload: dict | None = None) -> None:
    # `prev_hash`/`hash` sao sempre calculados pelo trigger de banco (ver
    # modelo AuditLog / migracao de audit_logs, Task 22): a aplicacao nunca
    # os define, eliminando a possibilidade de forjar a cadeia pela camada
    # de aplicacao.
    #
    # payload e serializado para uma string JSON e o bind e convertido
    # explicitamente para jsonb (`CAST(... AS jsonb)`): o driver asyncpg nao
    # sabe adaptar um dict Python para o tipo jsonb da coluna quando o SQL e
    # texto cru (text()), fora do ORM/tipo JSONB do SQLAlchemy. (Nao se usa
    # `:payload::jsonb` porque o parser de bind parameters do text() trata
    # "::" apos um nome de bind como escape de um `:` literal, quebrando o
    # nome do parametro.)
    await session.execute(text("""
        INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, resource_type, resource_id, payload, created_at)
        VALUES (gen_random_uuid(), :tenant_id, :actor_user_id, :action, :resource_type, :resource_id, CAST(:payload AS jsonb), :created_at)
    """), {
        "tenant_id": tenant_id, "actor_user_id": actor_user_id, "action": action,
        "resource_type": resource_type, "resource_id": resource_id,
        "payload": json.dumps(payload) if payload is not None else None,
        "created_at": datetime.now(timezone.utc),
    })
    # Best-effort, disparado antes do commit da transacao da requisicao
    # (que so acontece no fim de get_db) -- ver "Premissas" do plano.
    fire_and_forget_index(tenant_id, "audit", {
        "action": action, "resource_type": resource_type, "resource_id": resource_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
