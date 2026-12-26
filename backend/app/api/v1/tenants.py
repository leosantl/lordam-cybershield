# backend/app/api/v1/tenants.py
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.models.tenant import Tenant
from app.schemas.tenant import TenantOut, TenantUpdate
from app.core.audit import write_audit_event

router = APIRouter(prefix="/v1/tenants", tags=["tenants"])


def _require_permission_dep(code: str):
    # Nota do plano (linha 2051): `require_permission` (Task 35) espera
    # `current_user` por injeção direta, nao e ele mesmo uma dependency do
    # FastAPI. Este wrapper encadeia get_current_user como Depends interno
    # e so entao aplica require_permission(code) ao resultado, permitindo
    # usa-lo como `Depends(_require_permission_dep("tenants.manage"))`.
    def _dependency(user: dict = Depends(get_current_user)) -> dict:
        return require_permission(code)(user)
    return _dependency


@router.get("", response_model=list[TenantOut])
async def list_tenants(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    rows = (await db.execute(select(Tenant))).scalars().all()  # RLS restringe ao tenant da sessao
    return rows


@router.patch("/{tenant_id}", response_model=TenantOut)
async def update_tenant(tenant_id: str, payload: TenantUpdate, db: AsyncSession = Depends(get_db),
                         user=Depends(get_current_user), _=Depends(_require_permission_dep("tenants.manage"))):
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one()
    if payload.name:
        tenant.name = payload.name
    await write_audit_event(db, tenant_id=user["tenant_id"], actor_user_id=user["user_id"],
                             action="tenant.update", resource_type="tenant", resource_id=tenant_id)
    return tenant
