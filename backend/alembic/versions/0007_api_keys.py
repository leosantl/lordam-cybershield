import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"


def upgrade():
    op.create_table(
        "api_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("key_hash", sa.String(length=255), nullable=False, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_api_keys_tenant_id"), "api_keys", ["tenant_id"], unique=False)
    # api_keys e tenant-scoped, como tenants/organizations/users (Tasks 14/15/17):
    # a aplicacao (lordam_app) precisa criar chaves (INSERT), ler (SELECT) e
    # atualizar campos mutaveis em runtime -- is_active (revogacao de chave, sem
    # soft delete dedicado: revogar = por is_active=False) e expires_at (ajuste de
    # validade). Por isso concedemos SELECT, INSERT, UPDATE, seguindo o mesmo
    # precedente de users/tenants/organizations. Nao concedemos DELETE: a
    # revogacao de uma chave e feita via UPDATE (is_active=False), nunca removendo
    # a linha -- preserva o historico de chaves emitidas/revogadas.
    op.execute("GRANT SELECT, INSERT, UPDATE ON api_keys TO lordam_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT, UPDATE ON api_keys FROM lordam_app")
    op.drop_index(op.f("ix_api_keys_tenant_id"), table_name="api_keys")
    op.drop_table("api_keys")
