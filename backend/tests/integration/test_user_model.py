import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.user import User


@pytest.mark.asyncio
async def test_user_table_roundtrip():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-user-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        u = User(tenant_id=t.id, email="user@acme.test", password_hash="hashed")
        session.add(u)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        got = (await session.execute(select(User).where(User.email == "user@acme.test"))).scalar_one()
        assert got.email == "user@acme.test"
        assert got.tenant_id == t.id


@pytest.mark.asyncio
async def test_user_email_unique_per_tenant():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-user-unique-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        u1 = User(tenant_id=t.id, email="dup@acme.test", password_hash="hashed")
        session.add(u1)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        u2 = User(tenant_id=t.id, email="dup@acme.test", password_hash="hashed")
        session.add(u2)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()
