import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal

TABLES = [
    "organizations",
    "users",
    "user_roles",
    "api_keys",
    "service_health",
    "agent_versions",
    "retention_policies",
    "audit_logs",
]


@pytest.mark.asyncio
async def test_no_rows_visible_without_tenant_context(tenant_a, tenant_a_user):
    async with AsyncSessionLocal() as session:
        # Nenhum SET app.current_tenant_id foi feito nesta sessao.
        for table in TABLES:
            result = await session.execute(text(f"SELECT count(*) FROM {table}"))
            assert result.scalar() == 0, f"{table} vazou dados sem contexto de tenant"


@pytest.mark.asyncio
async def test_rows_visible_only_for_own_tenant(tenant_a, tenant_b, tenant_a_user, tenant_b_user):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        result = await session.execute(text("SELECT count(*) FROM users"))
        assert result.scalar() == 1  # so o usuario do tenant A
