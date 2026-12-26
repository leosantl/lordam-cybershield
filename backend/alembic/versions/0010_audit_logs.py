from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"

def upgrade():
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100)),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True)),
        sa.Column("payload", postgresql.JSONB),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("prev_hash", sa.CHAR(64), nullable=False),
        sa.Column("hash", sa.CHAR(64), nullable=False),
    )
    op.create_index("ix_audit_logs_tenant_id", "audit_logs", ["tenant_id"])

    op.execute("""
        CREATE OR REPLACE FUNCTION audit_logs_hash_chain() RETURNS trigger AS $$
        DECLARE
            prev char(64);
        BEGIN
            SELECT hash INTO prev FROM audit_logs
                WHERE tenant_id = NEW.tenant_id ORDER BY created_at DESC, id DESC LIMIT 1;
            NEW.prev_hash := COALESCE(prev, repeat('0', 64));
            NEW.hash := encode(digest(
                NEW.tenant_id::text || NEW.actor_user_id::text || NEW.action ||
                COALESCE(NEW.resource_type,'') || COALESCE(NEW.resource_id::text,'') ||
                COALESCE(NEW.payload::text,'') || NEW.created_at::text || NEW.prev_hash,
                'sha256'), 'hex');
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER trg_audit_logs_hash_chain BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_hash_chain();")

    op.execute("""
        CREATE OR REPLACE FUNCTION audit_logs_block_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs e append-only: % nao e permitido', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER trg_audit_logs_block_update BEFORE UPDATE ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_block_mutation();")
    op.execute("CREATE TRIGGER trg_audit_logs_block_delete BEFORE DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_block_mutation();")

    op.execute("GRANT SELECT, INSERT ON audit_logs TO lordam_app")
    op.execute("REVOKE UPDATE, DELETE ON audit_logs FROM PUBLIC")

def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_block_delete ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_block_update ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_hash_chain ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_block_mutation")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_hash_chain")
    op.drop_table("audit_logs")
