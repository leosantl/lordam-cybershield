import pytest
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.rbac import Role

@pytest.mark.asyncio
async def test_seeded_roles_exist():
    from app.scripts.seed import seed_roles_and_permissions
    async with AsyncSessionLocal() as session:
        await seed_roles_and_permissions(session)
        names = {r.name for r in (await session.execute(select(Role))).scalars()}
        assert {"administrador", "analista", "cliente"} <= names
