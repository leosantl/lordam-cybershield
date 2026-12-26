# backend/app/api/v1/auth.py
#
# Implementacao do Task 29, com dois ajustes ja aplicados nas Tasks
# 22/23/24/27 (ver comentarios em app/database.py e tests/conftest.py):
#
# 1. "SET LOCAL app.current_tenant_id = :t" nao aceita bind parameters no
#    Postgres. Usamos `SELECT set_config('app.current_tenant_id', :t, true)`,
#    equivalente a SET LOCAL (dura so a transacao atual) mas aceitando
#    bind parameters.
#
# 2. O codigo literal do plano (linhas 1625-1639) insere o Tenant (flush)
#    ANTES de chamar set_config. Mas a Task 23 habilitou FORCE ROW LEVEL
#    SECURITY em `tenants` com uma policy `WITH CHECK (id = current_setting
#    ('app.current_tenant_id', true)::uuid)`. Se o INSERT do Tenant
#    acontece antes de app.current_tenant_id estar setado, o WITH CHECK
#    rejeita a linha (current_setting vazio != tenant.id). Por isso
#    geramos o uuid do tenant no cliente (uuid.uuid4(), que e o mesmo
#    default que UUIDPKMixin usaria) e chamamos set_config com esse uuid
#    ANTES de construir/inserir o Tenant. A partir dai app.current_tenant_id
#    ja esta setado para o resto da transacao (set_config com is_local=true
#    dura ate o commit/rollback), entao os inserts seguintes de User e
#    UserRole (cujo tenant_id = tenant.id) tambem satisfazem a mesma policy
#    nas tabelas users/user_roles sem precisar de nenhum ajuste adicional.
import uuid

from fastapi import APIRouter
from sqlalchemy import select, text

from app.core.security import hash_password
from app.database import AsyncSessionLocal
from app.models.rbac import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.schemas.auth import RegisterRequest

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/register", status_code=201)
async def register(payload: RegisterRequest):
    async with AsyncSessionLocal() as session:
        tenant_id = uuid.uuid4()
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": str(tenant_id)},
        )

        tenant = Tenant(
            id=tenant_id,
            name=payload.tenant_name,
            slug=f"{payload.tenant_name.lower()}-{uuid.uuid4().hex[:8]}",
        )
        session.add(tenant)
        await session.flush()

        admin_role = (await session.execute(select(Role).where(Role.name == "administrador"))).scalar_one()
        user = User(tenant_id=tenant.id, email=payload.email, password_hash=hash_password(payload.password))
        session.add(user)
        await session.flush()
        session.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=admin_role.id))
        await session.commit()
        return {"id": str(user.id), "email": user.email, "tenant_id": str(tenant.id)}
