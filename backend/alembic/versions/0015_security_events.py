# backend/alembic/versions/0015_security_events.py
#
# Fase 2 (SIEM-lite): telemetria de autenticacao falha (login/MFA/API key),
# que hoje nao gera nenhum registro (so acoes administrativas bem-sucedidas
# viram audit_logs). Sem hash-chain -- nao e trilha administrativa imutavel
# como audit_logs, e telemetria de seguranca de maior volume.
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015"
down_revision = "0014"


def upgrade():
    op.create_table(
        "security_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("detail", postgresql.JSONB),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_security_events_tenant_id", "security_events", ["tenant_id"])
    op.create_index("ix_security_events_created_at", "security_events", ["created_at"])

    op.execute("ALTER TABLE security_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE security_events FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_security_events ON security_events
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    # DELETE e necessario para o job de retencao (Task 19); sem UPDATE --
    # nada nesta fase altera um evento ja gravado.
    op.execute("GRANT SELECT, INSERT, DELETE ON security_events TO lordam_app")


def downgrade():
    op.execute("DROP POLICY IF EXISTS tenant_isolation_security_events ON security_events")
    op.execute("ALTER TABLE security_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE security_events DISABLE ROW LEVEL SECURITY")
    op.drop_table("security_events")
