# backend/alembic/versions/0014_api_key_lookup_role.py
#
# Issue #4: autenticacao via API key (X-API-Key) para POST /v1/health/heartbeat.
#
# `authenticate_api_key` (app/services/api_key_service.py) precisa localizar
# a linha de `api_keys` pelo hash da chave ANTES de saber qual e o tenant da
# chamada -- e exatamente o tenant_id dessa linha que decide, depois, qual
# tenant sera usado no resto da requisicao (heartbeat). Mas `api_keys` tem
# FORCE ROW LEVEL SECURITY (Task 0011) com a policy
# `tenant_id = current_setting('app.current_tenant_id', true)::uuid`: sem
# app.current_tenant_id ja setado, a role normal da aplicacao (lordam_app,
# NOBYPASSRLS) nao enxerga NENHUMA linha de api_keys, para nenhum tenant --
# exatamente o mesmo problema de "ovo e galinha" ja resolvido para o lookup
# de usuario por e-mail na etapa 1 do login (Task 30/0012, lordam_login_lookup).
#
# Esta migracao cria a mesma solucao, adaptada para api_keys: uma role
# dedicada e minima, `lordam_api_key_lookup`:
#   - NOSUPERUSER NOCREATEDB NOCREATEROLE: nenhum privilegio administrativo.
#   - BYPASSRLS: necessario pelo mesmo motivo de lordam_login_lookup acima.
#   - GRANT SELECT apenas nas colunas (id, tenant_id, name, key_hash,
#     is_active, expires_at) de `api_keys` -- as unicas que
#     `authenticate_api_key` le (key_hash no WHERE, as demais no SELECT/
#     filtro de is_active/expires_at). Nenhum INSERT/UPDATE/DELETE, nenhuma
#     outra tabela.
#
# Senha vem de POSTGRES_API_KEY_LOOKUP_PASSWORD (variavel de ambiente), nunca
# hardcoded -- mesmo padrao ja corrigido para lordam_app/lordam_login_lookup
# na issue #1 (migracoes 0001/0012/0013). Fallback "change_me_in_env" mantido
# para nao quebrar CI/dev que ainda nao definem essa variavel.
import os

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade():
    password = os.environ.get("POSTGRES_API_KEY_LOOKUP_PASSWORD", "change_me_in_env")
    escaped_password = password.replace("'", "''")
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_api_key_lookup') THEN
                CREATE ROLE lordam_api_key_lookup LOGIN PASSWORD '{escaped_password}'
                    NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;
            END IF;
        END $$;
    """)
    op.execute("GRANT CONNECT ON DATABASE lordam TO lordam_api_key_lookup")
    op.execute(
        "GRANT SELECT (id, tenant_id, name, key_hash, is_active, expires_at) "
        "ON api_keys TO lordam_api_key_lookup"
    )


def downgrade():
    op.execute("REVOKE SELECT (id, tenant_id, name, key_hash, is_active, expires_at) ON api_keys FROM lordam_api_key_lookup")
    op.execute("REVOKE CONNECT ON DATABASE lordam FROM lordam_api_key_lookup")
    op.execute("DROP ROLE IF EXISTS lordam_api_key_lookup")
