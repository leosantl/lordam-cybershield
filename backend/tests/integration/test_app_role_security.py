import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_app_role_has_no_bypassrls_and_is_not_superuser():
    async with AsyncSessionLocal() as session:
        row = (await session.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ))).one()
        assert row.rolsuper is False
        assert row.rolbypassrls is False
