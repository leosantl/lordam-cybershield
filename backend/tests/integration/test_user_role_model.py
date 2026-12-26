import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.user import User
from app.models.rbac import Role
from app.models.user_role import UserRole


@pytest.mark.asyncio
async def test_user_role_table_roundtrip():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-user-role-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        u = User(tenant_id=t.id, email="user-role@acme.test", password_hash="hashed")
        session.add(u)
        await session.commit()

        # `roles` nao tem tenant_id e nao e afetada por RLS.
        role = (await session.execute(select(Role).where(Role.name == "analista"))).scalar_one()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        ur = UserRole(tenant_id=t.id, user_id=u.id, role_id=role.id)
        session.add(ur)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        got = (
            await session.execute(
                select(UserRole).where(UserRole.user_id == u.id, UserRole.role_id == role.id)
            )
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.user_id == u.id
        assert got.role_id == role.id


@pytest.mark.asyncio
async def test_user_role_unique_per_tenant_user_role():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-user-role-unique-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        u = User(tenant_id=t.id, email="user-role-dup@acme.test", password_hash="hashed")
        session.add(u)
        await session.commit()

        role = (await session.execute(select(Role).where(Role.name == "analista"))).scalar_one()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        ur1 = UserRole(tenant_id=t.id, user_id=u.id, role_id=role.id)
        session.add(ur1)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        ur2 = UserRole(tenant_id=t.id, user_id=u.id, role_id=role.id)
        session.add(ur2)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()
