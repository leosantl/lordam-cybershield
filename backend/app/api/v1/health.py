# backend/app/api/v1/health.py
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.services.heartbeat_service import register_heartbeat

router = APIRouter(prefix="/v1/health", tags=["health"])

@router.post("/heartbeat", status_code=201)
async def heartbeat(payload: dict, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    row = await register_heartbeat(db, tenant_id=user["tenant_id"], agent_name=payload["agent_name"], version=payload["version"])
    return {"status": row.status}
