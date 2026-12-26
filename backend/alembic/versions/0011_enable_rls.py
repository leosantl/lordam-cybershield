# backend/alembic/versions/0011_enable_rls.py
from alembic import op

revision = "0011"
down_revision = "0010"

TABLES = ["organizations", "users", "user_roles", "api_keys", "service_health", "agent_versions", "retention_policies"]

def upgrade():
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
                USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
        """)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO lordam_app")

    # audit_logs: mesma politica de leitura, mas sem permitir UPDATE/DELETE (ja revogado na 0010).
    op.execute("ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_audit_logs ON audit_logs
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)

    # tenants: cada sessao so enxerga a propria linha do tenant corrente.
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_tenants ON tenants
            USING (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    op.execute("GRANT SELECT, UPDATE ON tenants TO lordam_app")

def downgrade():
    for table in TABLES + ["audit_logs", "tenants"]:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
