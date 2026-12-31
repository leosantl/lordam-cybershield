# backend/app/services/tenant_service.py
#
# Criacao de uma empresa (tenant) com seu primeiro administrador. Usada pelo
# cadastro publico (POST /v1/auth/register) e pelo CLI de operacao
# (app/scripts/manage.py), unico caminho em producao.
import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.rbac import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


async def create_tenant_with_admin(
    session: AsyncSession, *, tenant_name: str, email: str, password: str
) -> User:
    tenant_id = uuid.uuid4()
    # FORCE ROW LEVEL SECURITY em `tenants` exige app.current_tenant_id igual
    # ao id da propria linha ANTES do insert (ver cabecalho de auth.py).
    await session.execute(
        text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)}
    )
    session.add(Tenant(id=tenant_id, name=tenant_name, slug=f"{tenant_name.lower()}-{uuid.uuid4().hex[:8]}"))
    await session.flush()

    admin_role = (await session.execute(select(Role).where(Role.name == "administrador"))).scalar_one()
    user = User(tenant_id=tenant_id, email=email, password_hash=hash_password(password))
    session.add(user)
    await session.flush()
    session.add(UserRole(tenant_id=tenant_id, user_id=user.id, role_id=admin_role.id))
    await session.flush()
    return user
