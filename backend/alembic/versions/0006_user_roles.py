import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_table(
        "user_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", "role_id", name="uq_user_roles"),
    )
    op.create_index(op.f("ix_user_roles_tenant_id"), "user_roles", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_user_roles_user_id"), "user_roles", ["user_id"], unique=False)
    op.create_index(op.f("ix_user_roles_role_id"), "user_roles", ["role_id"], unique=False)
    # user_roles e uma tabela de associacao tenant-scoped (atribuicao de papeis a
    # usuarios), diferente dos catalogos roles/permissions (Task 17, SELECT+INSERT
    # apenas) e tambem diferente de tenants/organizations/users (Tasks 14/15/17,
    # SELECT+INSERT+UPDATE): aqui nao existe nenhum atributo mutavel alem das tres
    # colunas que compoem a UniqueConstraint (tenant_id, user_id, role_id) -- nao
    # faz sentido dar UPDATE, pois "mudar" uma atribuicao de papel nao e editar uma
    # linha, e sim revogar (DELETE) e, se for o caso, criar uma nova (INSERT). Como
    # nao ha soft delete (sem coluna deleted_at) nesta tabela, a revogacao de um
    # papel exige um DELETE real. Por isso concedemos SELECT, INSERT, DELETE --
    # cobrindo exatamente as operacoes de runtime (consultar, atribuir e revogar
    # papeis) e omitindo UPDATE.
    op.execute("GRANT SELECT, INSERT, DELETE ON user_roles TO lordam_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT, DELETE ON user_roles FROM lordam_app")
    op.drop_index(op.f("ix_user_roles_role_id"), table_name="user_roles")
    op.drop_index(op.f("ix_user_roles_user_id"), table_name="user_roles")
    op.drop_index(op.f("ix_user_roles_tenant_id"), table_name="user_roles")
    op.drop_table("user_roles")
