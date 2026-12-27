# backend/app/api/v1/health.py
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.models.health import ServiceHealth
from app.services.heartbeat_service import register_heartbeat

router = APIRouter(prefix="/v1/health", tags=["health"])

@router.post("/heartbeat", status_code=201)
async def heartbeat(payload: dict, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    row = await register_heartbeat(db, tenant_id=user["tenant_id"], agent_name=payload["agent_name"], version=payload["version"])
    return {"status": row.status}

@router.get("/status")
async def health_status(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("health.read")(user)
    rows = (await db.execute(select(ServiceHealth))).scalars().all()
    return [{"agent_name": r.agent_name, "status": r.status, "last_heartbeat_at": r.last_heartbeat_at.isoformat()} for r in rows]
