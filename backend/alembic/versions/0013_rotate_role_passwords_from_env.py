# backend/alembic/versions/0013_rotate_role_passwords_from_env.py
#
# Issue #1: as migracoes 0001 e 0012 passaram a ler a senha das roles
# lordam_app/lordam_login_lookup de POSTGRES_APP_PASSWORD/
# POSTGRES_LOGIN_LOOKUP_PASSWORD em vez de ter o literal "change_me_in_env"
# hardcoded. Porem editar o conteudo de uma migracao ja aplicada NAO a
# re-executa em bancos que ja rodaram ate a revisao 0012 (inclusive o
# nosso proprio banco de dev, e qualquer ambiente que ja tenha rodado
# `alembic upgrade head` antes desse fix): o Alembic so roda o `upgrade()`
# de cada revisao uma vez, marcando-a como aplicada em `alembic_version`.
# Por isso esta migracao nova e necessaria: e ela, e so ela, que de fato
# muda a senha das roles em um banco ja existente quando um operador
# define um valor real nas variaveis de ambiente e roda
# `alembic upgrade head` novamente.
import os

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade():
    app_password = os.environ.get("POSTGRES_APP_PASSWORD", "change_me_in_env")
    login_lookup_password = os.environ.get("POSTGRES_LOGIN_LOOKUP_PASSWORD", "change_me_in_env")
    escaped_app_password = app_password.replace("'", "''")
    escaped_login_lookup_password = login_lookup_password.replace("'", "''")
    op.execute(f"ALTER ROLE lordam_app PASSWORD '{escaped_app_password}'")
    op.execute(f"ALTER ROLE lordam_login_lookup PASSWORD '{escaped_login_lookup_password}'")


def downgrade():
    # No-op documentado: a senha anterior a esta migracao nao e conhecida
    # (nunca foi armazenada em texto puro em lugar nenhum acessivel aqui),
    # entao nao ha como reverter com seguranca de forma automatica.
    pass
