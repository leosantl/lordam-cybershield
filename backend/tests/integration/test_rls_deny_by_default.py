import uuid

import asyncpg
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.config import get_settings
from app.core.security import hash_password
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


def _owner_dsn() -> str:
    # asyncpg nao entende o sufixo "+asyncpg" usado pelo SQLAlchemy.
    return get_settings().database_url_owner.replace("postgresql+asyncpg://", "postgresql://")


async def _insert_tenant_as_owner(tenant_id: uuid.UUID, name: str, slug: str) -> None:
    # Com FORCE ROW LEVEL SECURITY em `tenants`, a sessao da aplicacao
    # (role lordam_app) so consegue inserir uma linha cujo id bata com
    # app.current_tenant_id ja configurado -- o que e impossivel para a
    # PRIMEIRA linha do tenant (galinha-e-ovo). Por isso o setup de fixtures
    # usa a conexao `owner` (lordam_owner), que e superuser do Postgres e
    # portanto ignora RLS por completo, exatamente como descrito no plano.
    conn = await asyncpg.connect(_owner_dsn())
    try:
        await conn.execute(
            "INSERT INTO tenants (id, name, slug, is_active) VALUES ($1, $2, $3, true)",
            tenant_id,
            name,
            slug,
        )
    finally:
        await conn.close()


async def _insert_user_as_owner(user_id: uuid.UUID, tenant_id: uuid.UUID, email: str, password_hash: str) -> None:
    conn = await asyncpg.connect(_owner_dsn())
    try:
        await conn.execute(
            "INSERT INTO users (id, tenant_id, email, password_hash, mfa_enabled, is_active) "
            "VALUES ($1, $2, $3, $4, false, true)",
            user_id,
            tenant_id,
            email,
            password_hash,
        )
    finally:
        await conn.close()


class _TenantRow:
    def __init__(self, id: uuid.UUID):
        self.id = id


class _UserRow:
    def __init__(self, id: uuid.UUID, tenant_id: uuid.UUID):
        self.id = id
        self.tenant_id = tenant_id


@pytest_asyncio.fixture
async def tenant_a():
    tid = uuid.uuid4()
    await _insert_tenant_as_owner(tid, "Tenant A", f"tenant-a-rls-test-{tid}")
    return _TenantRow(tid)


@pytest_asyncio.fixture
async def tenant_b():
    tid = uuid.uuid4()
    await _insert_tenant_as_owner(tid, "Tenant B", f"tenant-b-rls-test-{tid}")
    return _TenantRow(tid)


@pytest_asyncio.fixture
async def tenant_a_user(tenant_a):
    uid = uuid.uuid4()
    await _insert_user_as_owner(uid, tenant_a.id, "admin@a.com", hash_password("Secret123!"))
    return _UserRow(uid, tenant_a.id)


@pytest_asyncio.fixture
async def tenant_b_user(tenant_b):
    uid = uuid.uuid4()
    await _insert_user_as_owner(uid, tenant_b.id, "admin@b.com", hash_password("Secret123!"))
    return _UserRow(uid, tenant_b.id)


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
