# backend/alembic/versions/0019_notifications.py
#
# Fase 4 (notificacoes de alertas por e-mail): fila de notificacoes,
# consumida pelo job de dispatch (app/jobs/notification_dispatch_job.py,
# Milestone seguinte). Mesmo padrao de RLS FORCE deny-by-default de toda
# tabela nova desde a Fase 1 (ver 0011_enable_rls.py e 0017_alerts.py).
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0019"
down_revision = "0018"


def upgrade():
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_email", sa.String(255), nullable=False),
        sa.Column("event_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pendente"),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_notifications_tenant_id", "notifications", ["tenant_id"])
    op.create_index("ix_notifications_alert_id", "notifications", ["alert_id"])
    # Hot-path do job de dispatch (a cada 2 minutos): notificacoes
    # pendentes/falhadas daquele tenant.
    op.create_index("ix_notifications_tenant_status", "notifications", ["tenant_id", "status"])

    op.execute("ALTER TABLE notifications ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_notifications ON notifications
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    # Sem DELETE: historico permanente, sem job de retencao especifico (YAGNI).
    op.execute("GRANT SELECT, INSERT, UPDATE ON notifications TO lordam_app")


def downgrade():
    op.execute("DROP POLICY IF EXISTS tenant_isolation_notifications ON notifications")
    op.execute("ALTER TABLE notifications NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications DISABLE ROW LEVEL SECURITY")
    op.drop_table("notifications")
