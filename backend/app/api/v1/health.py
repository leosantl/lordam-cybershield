# backend/app/api/v1/health.py
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.core.security import decode_access_token
from app.models.health import ServiceHealth
from app.services.api_key_service import authenticate_api_key
from app.services.heartbeat_service import register_heartbeat

router = APIRouter(prefix="/v1/health", tags=["health"])

@router.post("/heartbeat", status_code=201)
async def heartbeat(payload: dict, request: Request, db: AsyncSession = Depends(get_db)):
    # /v1/health/heartbeat e exempt de TenantContextMiddleware (issue #4,
    # ver app/middleware/tenant_context.py::EXEMPT_PATHS) -- agentes de
    # campo autenticam com uma ApiKey (X-API-Key), nao com uma sessao
    # humana logada (JWT). Chamadas manuais/administrativas existentes via
    # JWT continuam funcionando sem nenhuma mudanca de comportamento.
    api_key_header = request.headers.get("x-api-key")
    if api_key_header:
        api_key_row = await authenticate_api_key(db, api_key_header)
        if api_key_row is None:
            raise HTTPException(status_code=401, detail="invalid api key")
        tenant_id = api_key_row.tenant_id
    else:
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="not authenticated")
        try:
            claims = decode_access_token(auth_header.removeprefix("Bearer "))
        except Exception:
            raise HTTPException(status_code=401, detail="invalid token")
        tenant_id = claims["tenant_id"]

    # Necessario explicitamente aqui porque, ao contrario das rotas que
    # passam pelo TenantContextMiddleware, este path nao faz
    # request.state.tenant_id ser preenchido -- entao `get_db` (que so
    # chama set_config com base nesse state) nunca configura
    # app.current_tenant_id na sessao `db`. Sem este set_config explicito,
    # as policies de RLS (FORCE ROW LEVEL SECURITY) em service_health/
    # agent_versions bloqueariam a leitura/escrita feita por
    # register_heartbeat logo abaixo -- para QUALQUER tenant, inclusive o
    # correto.
    await db.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})

    row = await register_heartbeat(db, tenant_id=tenant_id, agent_name=payload["agent_name"], version=payload["version"])
    return {"status": row.status}

@router.get("/status")
async def health_status(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("health.read")(user)
    rows = (await db.execute(select(ServiceHealth))).scalars().all()
    return [{"agent_name": r.agent_name, "status": r.status, "last_heartbeat_at": r.last_heartbeat_at.isoformat()} for r in rows]
