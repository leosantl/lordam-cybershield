# backend/alembic/versions/0012_login_lookup_role.py
#
# Follow-up de revisao da Task 30 (login etapa 1): o lookup de usuario por
# e-mail precisa rodar sem app.current_tenant_id setado (o tenant ainda nao
# e conhecido nesse ponto do login), entao nao pode passar pela policy de
# FORCE ROW LEVEL SECURITY em `users` (Task 23) via a role normal da
# aplicacao (lordam_app). A primeira versao desse fix usava a conexao
# `lordam_owner` para essa consulta -- mas lordam_owner e o superusuario
# real do container Postgres (POSTGRES_USER, tambem usado para rodar as
# migracoes), com rolsuper=true e acesso irrestrito a todo o banco. Isso
# viola o principio de menor privilegio: o risco de uma rota de negocio
# usar uma conexao de superusuario e desproporcional ao que essa consulta
# de fato precisa (um SELECT em 3 colunas de uma tabela).
#
# Esta migracao cria uma role dedicada e minima, `lordam_login_lookup`:
#   - NOSUPERUSER NOCREATEDB NOCREATEROLE: nenhum privilegio administrativo.
#   - BYPASSRLS: necessario, pois e exatamente o motivo de existir -- sem
#     tenant_id conhecido, a policy de RLS de `users` nao libera nenhuma
#     linha para nenhuma role sujeita a RLS.
#   - GRANT SELECT apenas nas colunas (id, tenant_id, password_hash, email)
#     de `users`: nenhum INSERT/UPDATE/DELETE, nenhuma outra coluna, nenhuma
#     outra tabela. `email` precisa estar na lista mesmo nao aparecendo no
#     SELECT de saida da query (app/api/v1/auth.py::login so le id/tenant_id/
#     password_hash) porque o Postgres exige privilegio de SELECT em toda
#     coluna referenciada em QUALQUER parte da query, inclusive no WHERE --
#     sem isso, "WHERE email = :email" por si so gera permission denied,
#     mesmo que `email` nunca apareça na lista de colunas retornadas. Mesmo
#     assim, nenhum INSERT/UPDATE/DELETE e nenhuma outra coluna/tabela sao
#     acessiveis: um bug futuro no handler nao consegue escrever nada nem
#     ler outros dados.
#
# Padrao idempotente (DO $$ IF NOT EXISTS ... END $$) igual ao da role
# lordam_app na migracao 0001.
#
# Issue #1: a senha vem de POSTGRES_LOGIN_LOOKUP_PASSWORD (variavel de
# ambiente), nunca mais hardcoded no codigo da migracao. O fallback
# "change_me_in_env" e mantido para nao quebrar CI/dev que ainda nao
# definem essa variavel (ver .github/workflows/ci.yml).
import os

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade():
    password = os.environ.get("POSTGRES_LOGIN_LOOKUP_PASSWORD", "change_me_in_env")
    escaped_password = password.replace("'", "''")
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_login_lookup') THEN
                CREATE ROLE lordam_login_lookup LOGIN PASSWORD '{escaped_password}'
                    NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;
            END IF;
        END $$;
    """)
    op.execute("GRANT CONNECT ON DATABASE lordam TO lordam_login_lookup")
    op.execute("GRANT SELECT (id, tenant_id, password_hash, email) ON users TO lordam_login_lookup")


def downgrade():
    op.execute("REVOKE SELECT (id, tenant_id, password_hash, email) ON users FROM lordam_login_lookup")
    op.execute("REVOKE CONNECT ON DATABASE lordam FROM lordam_login_lookup")
    op.execute("DROP ROLE IF EXISTS lordam_login_lookup")
