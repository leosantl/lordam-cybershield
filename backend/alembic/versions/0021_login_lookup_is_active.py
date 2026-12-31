# backend/alembic/versions/0021_login_lookup_is_active.py
#
# Achado de auditoria (motivado pelo pedido de "resposta automatica para
# forca bruta de login"): a role lordam_login_lookup (migracao 0012) so
# tinha GRANT SELECT em (id, tenant_id, password_hash, email) -- SEM
# is_active. Como resultado, POST /v1/auth/login nunca sabia se a conta
# estava suspensa, e a suspensao feita pelas acoes SOAR existentes
# (app/core/soar_actions.py: suspend_user_on_mfa_burst e agora tambem
# suspend_user_on_login_failed_burst) era puramente cosmetica -- so
# gravava um security_event e um alerta, sem de fato bloquear login
# nenhum. Esta migracao concede SELECT em is_active, para que
# app/api/v1/auth.py::login possa recusar a etapa 1 de uma conta
# suspensa.
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade():
    op.execute("GRANT SELECT (is_active) ON users TO lordam_login_lookup")


def downgrade():
    op.execute("REVOKE SELECT (is_active) ON users FROM lordam_login_lookup")
