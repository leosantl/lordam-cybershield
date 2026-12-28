import os

from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    # Issue #1: a senha da role lordam_app vem de POSTGRES_APP_PASSWORD
    # (variavel de ambiente), nunca mais hardcoded no codigo da migracao.
    # O fallback "change_me_in_env" e mantido para nao quebrar CI/dev que
    # ainda nao definem essa variavel (ver .github/workflows/ci.yml).
    password = os.environ.get("POSTGRES_APP_PASSWORD", "change_me_in_env")
    escaped_password = password.replace("'", "''")
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_app') THEN
                CREATE ROLE lordam_app LOGIN PASSWORD '{escaped_password}'
                    NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END $$;
    """)


def downgrade():
    op.execute("DROP ROLE IF EXISTS lordam_app")
