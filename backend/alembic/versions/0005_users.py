import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),
    )
    op.create_index(op.f("ix_users_tenant_id"), "users", ["tenant_id"], unique=False)
    # Tabela com escopo por tenant, como tenants/organizations (Tasks 14/15):
    # a aplicacao (lordam_app) precisa criar usuarios (INSERT), ler (SELECT) e
    # atualizar campos mutaveis em runtime -- password_hash (troca de senha),
    # mfa_enabled (ativacao de MFA), is_active (desativacao de conta) e
    # deleted_at (soft delete). Por isso concedemos SELECT, INSERT, UPDATE,
    # seguindo exatamente o mesmo precedente.
    op.execute("GRANT SELECT, INSERT, UPDATE ON users TO lordam_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT, UPDATE ON users FROM lordam_app")
    op.drop_index(op.f("ix_users_tenant_id"), table_name="users")
    op.drop_table("users")
