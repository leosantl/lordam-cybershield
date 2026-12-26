# backend/app/api/v1/audit.py
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.models.audit import AuditLog

router = APIRouter(prefix="/v1/audit-logs", tags=["audit"])

@router.get("")
async def list_audit_logs(limit: int = Query(50, le=200), offset: int = 0,
                           db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    rows = (await db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit).offset(offset)
    )).scalars().all()  # RLS garante que so vem o tenant da sessao
    return {"items": [
        {"id": str(r.id), "tenant_id": str(r.tenant_id), "action": r.action,
         "resource_type": r.resource_type, "created_at": r.created_at.isoformat(), "hash": r.hash}
        for r in rows
    ]}
