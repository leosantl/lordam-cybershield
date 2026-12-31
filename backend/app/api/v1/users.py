# backend/app/api/v1/users.py
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.rbac import require_permission
from app.core.security import hash_password
from app.core.audit import write_audit_event
from app.models.user import User
from app.models.rbac import Role
from app.models.user_role import UserRole
from app.schemas.user import UserCreate, UserOut
from app.services.user_service import reactivate_user

router = APIRouter(prefix="/v1/users", tags=["users"])


def _to_out(u: User) -> UserOut:
    return UserOut(id=str(u.id), email=u.email, tenant_id=str(u.tenant_id), is_active=u.is_active)


@router.get("", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_db), user=Depends(require_permission("users.manage"))):
    # Fix pos-auditoria de seguranca: faltava esta checagem (achado ALTO-2)
    # -- sem ela, qualquer membro autenticado do tenant, inclusive o papel
    # "cliente", conseguia enumerar e-mails/IDs de todos os usuarios do
    # tenant. Mesma permissao ja exigida por POST /v1/users. Agora aplicada
    # via Depends() em vez de chamada manual no corpo -- ver rbac.py.
    rows = (await db.execute(select(User))).scalars().all()  # RLS restringe ao tenant da sessao
    return [_to_out(r) for r in rows]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(payload: UserCreate, db: AsyncSession = Depends(get_db), user=Depends(require_permission("users.manage"))):
    tenant_id = user["tenant_id"]  # nunca de payload
    new_user = User(tenant_id=tenant_id, email=payload.email, password_hash=hash_password(payload.password))
    db.add(new_user)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="email ja cadastrado")
    role = (await db.execute(select(Role).where(Role.name == payload.role))).scalar_one()
    db.add(UserRole(tenant_id=tenant_id, user_id=new_user.id, role_id=role.id))
    await write_audit_event(db, tenant_id=tenant_id, actor_user_id=user["user_id"],
                             action="user.create", resource_type="user", resource_id=str(new_user.id))
    await db.flush()
    return _to_out(new_user)


@router.post("/{user_id}/reactivate", response_model=UserOut)
async def reactivate(
    user_id: uuid.UUID, db: AsyncSession = Depends(get_db), user=Depends(require_permission("users.manage"))
):
    # A sessao aberta sobrevive a suspensao ate expirar: sem isto, uma conta
    # suspensa se reativaria sozinha.
    if str(user_id) == user["user_id"]:
        raise HTTPException(status_code=403, detail="outro administrador precisa reativar esta conta")
    target = await reactivate_user(db, tenant_id=user["tenant_id"], user_id=user_id, resolved_by=user["user_id"])
    if target is None:
        raise HTTPException(status_code=404, detail="usuario nao encontrado")
    await write_audit_event(db, tenant_id=user["tenant_id"], actor_user_id=user["user_id"],
                             action="user.reactivate", resource_type="user", resource_id=str(target.id))
    await db.flush()
    return _to_out(target)
