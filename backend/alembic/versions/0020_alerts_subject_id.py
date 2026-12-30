# backend/alembic/versions/0020_alerts_subject_id.py
#
# SOAR (resposta automatizada a incidentes): ate aqui um Alert e sempre um
# agregado por tenant inteiro (ver 0017_alerts.py). Para uma regra poder
# agir sobre uma ENTIDADE especifica (ex.: suspender o usuario cujo MFA
# falhou repetidas vezes, revogar a api key usada de forma invalida
# repetidas vezes -- ver app/core/soar_actions.py e o campo subject_path
# de DetectionRule em app/core/detection_rules.py), cada entidade que
# atinge o limiar precisa do seu PROPRIO alerta, senao usuarios/chaves
# diferentes se fundiriam no mesmo registro de dedup.
#
# subject_id e nullable e nao tem FK (pode apontar para users.id OU
# api_keys.id, dependendo da regra) -- so um identificador de texto livre,
# NULL para as regras existentes (tenant inteiro, sem mudanca de
# comportamento).
from alembic import op
import sqlalchemy as sa

revision = "0020"
down_revision = "0019"


def upgrade():
    op.add_column("alerts", sa.Column("subject_id", sa.String(255), nullable=True))


def downgrade():
    op.drop_column("alerts", "subject_id")
