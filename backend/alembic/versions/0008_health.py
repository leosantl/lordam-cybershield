import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"


def upgrade():
    op.create_table(
        "agent_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("version", sa.String(length=50), nullable=False),
    )
    op.create_index(op.f("ix_agent_versions_tenant_id"), "agent_versions", ["tenant_id"], unique=False)

    op.create_table(
        "service_health",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(op.f("ix_service_health_tenant_id"), "service_health", ["tenant_id"], unique=False)

    # agent_versions e service_health sao tenant-scoped e escritas em runtime pelos
    # proprios agentes: agent_versions registra qual versao cada agente reportou,
    # service_health registra o ultimo heartbeat/status. A aplicacao (lordam_app)
    # precisa SELECT (consultar saude/versoes na UI/API), INSERT (novo agente
    # reportando pela primeira vez) e UPDATE (heartbeat/versao do mesmo agente
    # muda com o tempo -- nao faz sentido acumular uma linha nova a cada batimento).
    # Seguindo o mesmo precedente de api_keys/users/tenants/organizations, nao
    # concedemos DELETE: mesmo um agente desativado deve manter seu ultimo estado
    # conhecido/historico de versao, em vez de desaparecer da tabela.
    op.execute("GRANT SELECT, INSERT, UPDATE ON agent_versions TO lordam_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON service_health TO lordam_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT, UPDATE ON service_health FROM lordam_app")
    op.execute("REVOKE SELECT, INSERT, UPDATE ON agent_versions FROM lordam_app")
    op.drop_index(op.f("ix_service_health_tenant_id"), table_name="service_health")
    op.drop_table("service_health")
    op.drop_index(op.f("ix_agent_versions_tenant_id"), table_name="agent_versions")
    op.drop_table("agent_versions")
