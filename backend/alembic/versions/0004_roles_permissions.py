import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
    )
    op.create_index(op.f("ix_roles_name"), "roles", ["name"], unique=True)

    op.create_table(
        "permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
    )
    op.create_index(op.f("ix_permissions_code"), "permissions", ["code"], unique=True)

    # O plano descreve roles/permissions como catalogo somente leitura em runtime
    # ("GRANT SELECT ... escrita so via seed/migracao"). Na pratica o seed
    # (app/scripts/seed.py) roda via AsyncSessionLocal, que conecta como
    # lordam_app (DATABASE_URL_APP) -- a mesma role usada pela aplicacao em
    # runtime. Sem INSERT para lordam_app o seed (e o teste de integracao
    # test_rbac_seed.py) falhariam com erro de permissao. Por isso concedemos
    # SELECT + INSERT, seguindo o precedente das Tasks 14/15 (tenants,
    # organizations), mas omitimos UPDATE: o catalogo e inserido uma vez via
    # seed idempotente e nunca atualizado em runtime.
    op.execute("GRANT SELECT, INSERT ON roles, permissions TO lordam_app")


def downgrade():
    op.execute("REVOKE SELECT, INSERT ON roles, permissions FROM lordam_app")
    op.drop_index(op.f("ix_permissions_code"), table_name="permissions")
    op.drop_table("permissions")
    op.drop_index(op.f("ix_roles_name"), table_name="roles")
    op.drop_table("roles")
