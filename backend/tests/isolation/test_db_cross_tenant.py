# backend/tests/isolation/test_db_cross_tenant.py
#
# Task 60 (Milestone M9, linhas 3065-3096 do plano): isolamento multi-tenant
# via banco de dados -- tentativas deliberadas de burlar o RLS.
#
# Diferenca em relacao ao codigo literal do plano (linha 3079), pelo mesmo
# motivo ja documentado nas Tasks 22/23/24/27/29/30/33/37/45/51/52: "SET
# LOCAL app.current_tenant_id = :t" com bind parameter nao e sintaxe valida
# no Postgres (SET/SET LOCAL nao aceita bind parameters). Usamos
# `SELECT set_config('app.current_tenant_id', :t, true)`, que e equivalente
# (dura so a transacao atual, igual SET LOCAL) mas aceita bind parameters.
import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_cannot_read_other_tenant_rows_even_with_correct_filter_attempt(
    tenant_a, tenant_b, tenant_a_user, tenant_b_user
):
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": str(tenant_a.id)},
        )
        # Mesmo filtrando explicitamente pelo tenant B na clausula WHERE, o
        # RLS nao deixa a linha aparecer: a sessao esta "logada" como tenant A.
        result = await session.execute(
            text("SELECT count(*) FROM users WHERE tenant_id = :t"),
            {"t": str(tenant_b.id)},
        )
        assert result.scalar() == 0


@pytest.mark.asyncio
async def test_app_role_cannot_disable_rls():
    # AsyncSessionLocal conecta como `lordam_app` (ver app/database.py,
    # DATABASE_URL_APP), role que NAO e dona da tabela `users` -- a dona e
    # `lordam_owner` (role de migracao/superusuario, ver alembic). No
    # Postgres, so o dono da tabela ou um superusuario pode rodar
    # ALTER TABLE ... DISABLE ROW LEVEL SECURITY; `lordam_app` nao e nenhum
    # dos dois, entao a tentativa falha com permissao negada.
    async with AsyncSessionLocal() as session:
        with pytest.raises(Exception):
            await session.execute(text("ALTER TABLE users DISABLE ROW LEVEL SECURITY"))
