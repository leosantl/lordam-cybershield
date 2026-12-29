import json
import logging
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("lordam.security_events")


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


async def record_security_event_best_effort(*, tenant_id: str, event_type: str,
                                              ip_address: str | None = None, detail: dict | None = None) -> None:
    # Ponto unico de chamada para todos os pontos de captura (login falho,
    # mfa invalido, token expirado, api key invalida/expirada). Qualquer
    # falha aqui -- Postgres OU OpenSearch -- e so logada: perder um evento
    # de telemetria e aceitavel, perder disponibilidade da operacao
    # principal (login, heartbeat etc.) nao e.
    from app.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
            await write_security_event(session, tenant_id=tenant_id, event_type=event_type,
                                        ip_address=ip_address, detail=detail)
            await session.commit()
    except Exception:
        logger.exception("falha ao gravar security_event (tenant=%s, event_type=%s)", tenant_id, event_type)
        return

    try:
        from app.services.opensearch_client import fire_and_forget_index
        fire_and_forget_index(tenant_id, "security", {
            "event_type": event_type, "ip_address": ip_address, "detail": detail,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    except ImportError:
        # Removido assim que a Task 11 (opensearch_client.py) existir.
        pass
