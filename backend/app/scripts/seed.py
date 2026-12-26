# backend/app/scripts/seed.py
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rbac import Role, Permission

ROLES = ["administrador", "analista", "cliente"]
PERMISSIONS = [
    "tenants.manage", "users.manage", "audit.read",
    "apikeys.manage", "health.read", "health.write",
]

async def seed_roles_and_permissions(session: AsyncSession) -> None:
    existing = {r.name for r in (await session.execute(select(Role))).scalars()}
    for name in ROLES:
        if name not in existing:
            session.add(Role(name=name))
    existing_perms = {p.code for p in (await session.execute(select(Permission))).scalars()}
    for code in PERMISSIONS:
        if code not in existing_perms:
            session.add(Permission(code=code))
    await session.commit()

async def seed_roles_and_permissions_main():
    from app.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        await seed_roles_and_permissions(session)

if __name__ == "__main__":
    import asyncio
    asyncio.run(seed_roles_and_permissions_main())
