# backend/app/api/v1/api_keys.py
#
# Issue #4: CRUD de ApiKey. So quem tem a permissao "apikeys.manage" (hoje,
# apenas o papel "administrador" -- ver app/core/rbac.py::ROLE_PERMISSIONS)
# pode criar, listar ou revogar chaves do proprio tenant.
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import write_audit_event
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.models.api_key import ApiKey
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreateOut, ApiKeyOut
from app.services.api_key_service import generate_api_key, revoke_api_key

router = APIRouter(prefix="/v1/api-keys", tags=["api-keys"])


@router.post("", response_model=ApiKeyCreateOut, status_code=201)
async def create_api_key(
    payload: ApiKeyCreate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    require_permission("apikeys.manage")(user)
    tenant_id = user["tenant_id"]  # nunca do payload
    row, raw_key = await generate_api_key(db, tenant_id=tenant_id, name=payload.name, expires_at=payload.expires_at)
    await write_audit_event(
        db, tenant_id=tenant_id, actor_user_id=user["user_id"],
        action="apikey.create", resource_type="api_key", resource_id=str(row.id),
    )
    return ApiKeyCreateOut(id=str(row.id), name=row.name, api_key=raw_key, expires_at=row.expires_at)


@router.get("", response_model=list[ApiKeyOut])
async def list_api_keys(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("apikeys.manage")(user)
    rows = (await db.execute(select(ApiKey))).scalars().all()  # RLS restringe ao tenant da sessao
    return [
        ApiKeyOut(id=str(r.id), name=r.name, is_active=r.is_active, expires_at=r.expires_at, created_at=r.created_at)
        for r in rows
    ]


@router.delete("/{key_id}", status_code=204)
async def delete_api_key(key_id: str, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("apikeys.manage")(user)
    tenant_id = user["tenant_id"]
    revoked = await revoke_api_key(db, tenant_id=tenant_id, key_id=key_id)
    if not revoked:
        # 404 generico ("nao encontrada ou nao sua") -- nunca 403, para nao
        # vazar para o chamador se a chave existe em OUTRO tenant.
        raise HTTPException(status_code=404, detail="api key nao encontrada")
    await write_audit_event(
        db, tenant_id=tenant_id, actor_user_id=user["user_id"],
        action="apikey.revoke", resource_type="api_key", resource_id=key_id,
    )
    return None
