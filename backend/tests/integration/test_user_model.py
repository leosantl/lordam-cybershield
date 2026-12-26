import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.user import User


@pytest.mark.asyncio
async def test_user_table_roundtrip():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-user-test")
        session.add(t)
        await session.commit()

        u = User(tenant_id=t.id, email="user@acme.test", password_hash="hashed")
        session.add(u)
        await session.commit()

        got = (await session.execute(select(User).where(User.email == "user@acme.test"))).scalar_one()
        assert got.email == "user@acme.test"
        assert got.tenant_id == t.id


@pytest.mark.asyncio
async def test_user_email_unique_per_tenant():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme-user-unique-test")
        session.add(t)
        await session.commit()

        u1 = User(tenant_id=t.id, email="dup@acme.test", password_hash="hashed")
        session.add(u1)
        await session.commit()

        u2 = User(tenant_id=t.id, email="dup@acme.test", password_hash="hashed")
        session.add(u2)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()
