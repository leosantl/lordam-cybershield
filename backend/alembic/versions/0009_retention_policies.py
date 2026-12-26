import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"


def upgrade():
    op.create_table(
        "retention_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type", sa.String(length=100), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
    )
    op.create_index(op.f("ix_retention_policies_tenant_id"), "retention_policies", ["tenant_id"], unique=False)

    # retention_policies e tenant-scoped: cada linha define por quantos dias um
    # tipo de recurso (resource_type) deve ser mantido para aquele tenant. A
    # aplicacao (lordam_app) precisa SELECT (consultar a politica vigente antes
    # de expurgar dados), INSERT (tenant configura uma politica nova para um
    # resource_type) e UPDATE (administrador ajusta retention_days de uma
    # politica existente). Seguindo o mesmo precedente de api_keys/agent_versions/
    # service_health, nao concedemos DELETE: revogar/desativar uma politica e
    # feito via UPDATE, preservando o historico de qual retencao esteve vigente
    # em cada periodo (relevante para auditoria/compliance).
    op.execute("GRANT SELECT, INSERT, UPDATE ON retention_policies TO lordam_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT, UPDATE ON retention_policies FROM lordam_app")
    op.drop_index(op.f("ix_retention_policies_tenant_id"), table_name="retention_policies")
    op.drop_table("retention_policies")
