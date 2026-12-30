# backend/app/api/v1/users.py
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.core.security import hash_password
from app.core.audit import write_audit_event
from app.models.user import User
from app.models.rbac import Role
from app.models.user_role import UserRole
from app.schemas.user import UserCreate, UserOut

router = APIRouter(prefix="/v1/users", tags=["users"])

@router.get("", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    # Fix pos-auditoria de seguranca: faltava esta checagem (achado ALTO-2)
    # -- sem ela, qualquer membro autenticado do tenant, inclusive o papel
    # "cliente", conseguia enumerar e-mails/IDs de todos os usuarios do
    # tenant. Mesma permissao ja exigida por POST /v1/users.
    require_permission("users.manage")(user)
    rows = (await db.execute(select(User))).scalars().all()  # RLS restringe ao tenant da sessao
    return [UserOut(id=str(r.id), email=r.email, tenant_id=str(r.tenant_id)) for r in rows]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(payload: UserCreate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("users.manage")(user)
    tenant_id = user["tenant_id"]  # nunca de payload
    new_user = User(tenant_id=tenant_id, email=payload.email, password_hash=hash_password(payload.password))
    db.add(new_user)
    await db.flush()
    role = (await db.execute(select(Role).where(Role.name == payload.role))).scalar_one()
    db.add(UserRole(tenant_id=tenant_id, user_id=new_user.id, role_id=role.id))
    await write_audit_event(db, tenant_id=tenant_id, actor_user_id=user["user_id"],
                             action="user.create", resource_type="user", resource_id=str(new_user.id))
    await db.flush()
    return UserOut(id=str(new_user.id), email=new_user.email, tenant_id=str(tenant_id))
