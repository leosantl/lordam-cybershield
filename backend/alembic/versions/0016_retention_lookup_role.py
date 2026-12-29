# backend/alembic/versions/0016_retention_lookup_role.py
#
# Fix pos-Fase-2: run_retention_for_all_tenants (app/jobs/retention_job.py)
# precisa descobrir QUAIS politicas de retencao existem ANTES de saber qual
# tenant_id setar em app.current_tenant_id -- e exatamente o tenant_id de
# cada politica que decide, depois, qual tenant sera usado no resto da
# consulta de retencao. Mas `retention_policies` tem FORCE ROW LEVEL
# SECURITY (0011) com a policy `tenant_id = current_setting(...)::uuid`:
# sem app.current_tenant_id ja setado, a role normal da aplicacao
# (lordam_app, NOBYPASSRLS) nao enxerga NENHUMA linha de
# retention_policies, de nenhum tenant -- exatamente o mesmo problema de
# "ovo e galinha" ja resolvido para o lookup de usuario por e-mail
# (lordam_login_lookup, 0012) e de ApiKey por hash (lordam_api_key_lookup,
# 0014), mas nunca corrigido para a descoberta de politicas de retencao.
# Resultado real, em producao, desde o merge da Fase 2: o job de retencao
# nunca encontrava nenhuma politica e nunca apagava nada, silenciosamente
# (ver teste de regressao
# tests/integration/test_retention_job.py::test_run_retention_for_all_tenants_actually_deletes_expired_rows).
#
# Esta migracao cria a mesma solucao ja estabelecida para os dois outros
# casos: uma role dedicada e minima, `lordam_retention_lookup`:
#   - NOSUPERUSER NOCREATEDB NOCREATEROLE: nenhum privilegio administrativo.
#   - BYPASSRLS: necessario pelo mesmo motivo de lordam_login_lookup/
#     lordam_api_key_lookup.
#   - GRANT SELECT apenas nas colunas (tenant_id, resource_type,
#     retention_days) de `retention_policies` -- as unicas que
#     list_active_retention_policies (app/services/retention_lookup_service.py)
#     le. Nenhum INSERT/UPDATE/DELETE, nenhuma outra coluna, nenhuma outra
#     tabela.
#
# Senha vem de POSTGRES_RETENTION_LOOKUP_PASSWORD (variavel de ambiente),
# nunca hardcoded -- mesmo padrao de 0012/0014. Fallback "change_me_in_env"
# mantido para nao quebrar CI/dev que ainda nao definem essa variavel.
import os

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade():
    password = os.environ.get("POSTGRES_RETENTION_LOOKUP_PASSWORD", "change_me_in_env")
    escaped_password = password.replace("'", "''")
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_retention_lookup') THEN
                CREATE ROLE lordam_retention_lookup LOGIN PASSWORD '{escaped_password}'
                    NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;
            END IF;
        END $$;
    """)
    op.execute("GRANT CONNECT ON DATABASE lordam TO lordam_retention_lookup")
    op.execute(
        "GRANT SELECT (tenant_id, resource_type, retention_days) "
        "ON retention_policies TO lordam_retention_lookup"
    )


def downgrade():
    op.execute(
        "REVOKE SELECT (tenant_id, resource_type, retention_days) "
        "ON retention_policies FROM lordam_retention_lookup"
    )
    op.execute("REVOKE CONNECT ON DATABASE lordam FROM lordam_retention_lookup")
    op.execute("DROP ROLE IF EXISTS lordam_retention_lookup")
