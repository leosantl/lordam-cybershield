# backend/alembic/versions/0017_alerts.py
#
# Fase 3 (deteccao/alertas sobre o SIEM): alertas gerados pelo job de
# avaliacao de regras de limiar (ver app/core/detection_rules.py e
# app/jobs/detection_job.py, Milestones seguintes). Mesmo padrao de RLS
# FORCE deny-by-default de toda tabela nova desde a Fase 1 (ver
# 0011_enable_rls.py e 0015_security_events.py).
#
# Nota: revision 0016 ja foi usada por um hotfix independente mesclado
# antes desta Task (lordam_retention_lookup, ver
# 0016_retention_lookup_role.py) -- esta migracao encadeia a partir dele.
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0017"
down_revision = "0016"


def upgrade():
    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_name", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="aberto"),
        sa.Column("event_count", sa.Integer, nullable=False),
        sa.Column("window_minutes", sa.Integer, nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index("ix_alerts_tenant_id", "alerts", ["tenant_id"])
    # Suporta a consulta de deduplicacao do job (Milestone M4): "ja existe
    # alerta aberto/reconhecido para esta regra+tenant?", repetida a cada
    # minuto por tenant ativo x regra fixa.
    op.create_index("ix_alerts_tenant_rule_status", "alerts", ["tenant_id", "rule_name", "status"])

    op.execute("ALTER TABLE alerts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE alerts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_alerts ON alerts
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    # Sem DELETE: alertas nao sao apagados nesta fase, so resolvidos (UPDATE).
    op.execute("GRANT SELECT, INSERT, UPDATE ON alerts TO lordam_app")


def downgrade():
    op.execute("DROP POLICY IF EXISTS tenant_isolation_alerts ON alerts")
    op.execute("ALTER TABLE alerts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE alerts DISABLE ROW LEVEL SECURITY")
    op.drop_table("alerts")
