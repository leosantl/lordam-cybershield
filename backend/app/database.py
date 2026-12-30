# backend/app/database.py
from fastapi import Request
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from sqlalchemy import text as _text
from sqlalchemy.pool import NullPool
from app.config import get_settings

engine_app = create_async_engine(get_settings().database_url_app, poolclass=NullPool)
AsyncSessionLocal = async_sessionmaker(engine_app, expire_on_commit=False, class_=AsyncSession)

# Conexao com a role minima e dedicada `lordam_login_lookup` (Task 30,
# follow-up de seguranca -- ver alembic/versions/0012_login_lookup_role.py).
# Usada SOMENTE pelo lookup de usuario por e-mail na etapa 1 do login,
# quando o tenant_id ainda nao e conhecido: ver comentario detalhado em
# app/api/v1/auth.py::login.
#
# Importante: esta role NAO e `lordam_owner` (que e o superusuario real do
# container Postgres -- ver POSTGRES_USER em infra/docker-compose.yml, a
# mesma role que roda as migracoes). Uma primeira versao deste fix usava
# lordam_owner para esta consulta, mas isso violava o principio de menor
# privilegio: uma rota de negocio nao deve depender de uma conexao de
# superusuario so para um SELECT. `lordam_login_lookup` tem BYPASSRLS (o
# unico motivo de existir -- sem tenant_id conhecido, nenhuma role sujeita
# a RLS enxergaria a linha) mas NAO e superusuario e so tem GRANT SELECT
# em 4 colunas de `users` (id, tenant_id, password_hash, email -- a ultima
# necessaria so para o WHERE, ver migracao 0012) -- nada mais.
#
# Nenhuma outra rota de negocio deve usar esta conexao.
engine_login_lookup = create_async_engine(
    get_settings().database_url_login_lookup, poolclass=NullPool
)

# Conexao com a role minima e dedicada `lordam_api_key_lookup` (issue #4,
# ver alembic/versions/0014_api_key_lookup_role.py). Mesmo motivo de
# engine_login_lookup acima: `authenticate_api_key`
# (app/services/api_key_service.py) precisa localizar a ApiKey pelo hash
# ANTES de saber o tenant_id da chamada, e `api_keys` tem FORCE ROW LEVEL
# SECURITY -- uma sessao comum (sem app.current_tenant_id setado) nao
# enxergaria nenhuma linha, de nenhum tenant. lordam_api_key_lookup tem
# BYPASSRLS mas so GRANT SELECT nas colunas estritamente necessarias
# (id, tenant_id, name, key_hash, is_active, expires_at) -- nada mais.
engine_api_key_lookup = create_async_engine(
    get_settings().database_url_api_key_lookup, poolclass=NullPool
)
AsyncSessionApiKeyLookup = async_sessionmaker(
    engine_api_key_lookup, expire_on_commit=False, class_=AsyncSession
)

# Conexao com a role minima e dedicada `lordam_retention_lookup` (fix
# pos-Fase-2, ver alembic/versions/0016_retention_lookup_role.py). Mesmo
# motivo de engine_login_lookup/engine_api_key_lookup acima:
# run_retention_for_all_tenants (app/jobs/retention_job.py) precisa
# descobrir QUAIS politicas de retencao existem antes de saber qual
# tenant_id setar em app.current_tenant_id -- e `retention_policies` tem
# FORCE ROW LEVEL SECURITY (0011). Sem esta role, a sessao comum da
# aplicacao (lordam_app, NOBYPASSRLS) nao enxerga NENHUMA linha de
# retention_policies, de nenhum tenant, e o job nunca encontra nenhuma
# politica -- bug real, pre-existente, encontrado ao planejar a Fase 3 (ver
# tests/integration/test_retention_job.py::test_run_retention_for_all_tenants_actually_deletes_expired_rows).
# lordam_retention_lookup tem BYPASSRLS mas so GRANT SELECT nas colunas
# estritamente necessarias (tenant_id, resource_type, retention_days) --
# nada mais.
engine_retention_lookup = create_async_engine(
    get_settings().database_url_retention_lookup, poolclass=NullPool
)
AsyncSessionRetentionLookup = async_sessionmaker(
    engine_retention_lookup, expire_on_commit=False, class_=AsyncSession
)

# Conexao com a role minima e dedicada `lordam_tenant_lookup` (Fase 3, ver
# alembic/versions/0018_tenant_lookup_role.py). Mesmo motivo de
# engine_login_lookup/engine_api_key_lookup acima: o job de deteccao
# (app/jobs/detection_job.py) precisa descobrir quais tenants estao ativos
# ANTES de saber qual tenant_id setar em app.current_tenant_id -- e
# `tenants` tem FORCE ROW LEVEL SECURITY (0011). lordam_tenant_lookup tem
# BYPASSRLS mas so GRANT SELECT em (id, is_active) -- nada mais.
engine_tenant_lookup = create_async_engine(
    get_settings().database_url_tenant_lookup, poolclass=NullPool
)
AsyncSessionTenantLookup = async_sessionmaker(
    engine_tenant_lookup, expire_on_commit=False, class_=AsyncSession
)


async def check_db_connection() -> None:
    async with engine_app.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def get_db(request: Request):
    # Nota: o plano (Task 27) usa `SET LOCAL app.current_tenant_id = :tid`,
    # mas SET/SET LOCAL nao aceita bind parameters no Postgres. Usamos
    # `SELECT set_config(...)`, que e equivalente (dura so a transacao
    # atual) mas aceita bind parameters -- mesmo ajuste ja aplicado nas
    # Tasks 22/23/24 (ver tests/conftest.py).
    async with AsyncSessionLocal() as session:
        tenant_id = getattr(request.state, "tenant_id", None)
        if tenant_id:
            await session.execute(
                _text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(tenant_id)},
            )
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
