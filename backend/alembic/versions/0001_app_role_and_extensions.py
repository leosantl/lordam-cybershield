from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_app') THEN
                CREATE ROLE lordam_app LOGIN PASSWORD 'change_me_in_env'
                    NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END $$;
    """)


def downgrade():
    op.execute("DROP ROLE IF EXISTS lordam_app")
