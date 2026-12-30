# backend/alembic/versions/0018_tenant_lookup_role.py
#
# Fase 3: o job de deteccao (app/jobs/detection_job.py) precisa descobrir
# QUAIS tenants estao ativos antes de poder setar app.current_tenant_id e
# avaliar as regras fixas para cada um -- mesmo problema de "ovo e galinha"
# ja resolvido para o lookup de usuario por e-mail (lordam_login_lookup,
# 0012), de ApiKey por hash (lordam_api_key_lookup, 0014) e de politicas de
# retencao (lordam_retention_lookup, 0016 -- hotfix independente mesclado
# antes desta Task): com FORCE ROW LEVEL SECURITY em `tenants`
# (0011_enable_rls.py), a role normal da aplicacao (lordam_app,
# NOBYPASSRLS) nao enxerga NENHUMA linha de `tenants` antes de
# app.current_tenant_id estar setado -- e sabe-lo exige, justamente, ja
# conhecer o tenant_id. Ver a Premissa "Descoberta de 'tenants ativos' pelo
# job" no cabecalho deste plano.
#
# Esta migracao cria a mesma solucao ja estabelecida para os outros tres
# casos: uma role dedicada e minima, `lordam_tenant_lookup`:
#   - NOSUPERUSER NOCREATEDB NOCREATEROLE: nenhum privilegio administrativo.
#   - BYPASSRLS: necessario pelo mesmo motivo de lordam_login_lookup/
#     lordam_api_key_lookup/lordam_retention_lookup.
#   - GRANT SELECT apenas nas colunas (id, is_active) de `tenants` --
#     `is_active` precisa estar no GRANT mesmo so aparecendo no WHERE da
#     consulta (list_active_tenant_ids, Task 3), pelo mesmo motivo
#     documentado em 0012 sobre a coluna `email`. Nenhum INSERT/UPDATE/
#     DELETE, nenhuma outra coluna, nenhuma outra tabela.
#
# Senha vem de POSTGRES_TENANT_LOOKUP_PASSWORD (variavel de ambiente),
# nunca hardcoded -- mesmo padrao de 0012/0014/0016. Fallback
# "change_me_in_env" mantido para nao quebrar CI/dev que ainda nao definem
# essa variavel.
import os

from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade():
    password = os.environ.get("POSTGRES_TENANT_LOOKUP_PASSWORD", "change_me_in_env")
    escaped_password = password.replace("'", "''")
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_tenant_lookup') THEN
                CREATE ROLE lordam_tenant_lookup LOGIN PASSWORD '{escaped_password}'
                    NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;
            END IF;
        END $$;
    """)
    op.execute("GRANT CONNECT ON DATABASE lordam TO lordam_tenant_lookup")
    op.execute("GRANT SELECT (id, is_active) ON tenants TO lordam_tenant_lookup")


def downgrade():
    op.execute("REVOKE SELECT (id, is_active) ON tenants FROM lordam_tenant_lookup")
    op.execute("REVOKE CONNECT ON DATABASE lordam FROM lordam_tenant_lookup")
    op.execute("DROP ROLE IF EXISTS lordam_tenant_lookup")
