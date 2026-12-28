#!/bin/sh
# Papel de runtime da aplicação: NUNCA superuser, NUNCA BYPASSRLS.
# As migrações rodam com o usuário "owner" (POSTGRES_USER); o app conecta
# com este papel, garantindo que FORCE ROW LEVEL SECURITY se aplique sempre.
#
# Issue #1: antes, a senha dessa role vinha hardcoded ("change_me_in_env")
# diretamente neste arquivo .sql, duplicando (e podendo divergir de) a
# mesma role já criada de forma idempotente, a partir de variável de
# ambiente, pela migração backend/alembic/versions/0001_app_role_and_extensions.py.
# Este script roda apenas uma vez, quando o volume do Postgres é
# inicializado vazio (docker-entrypoint-initdb.d), então foi convertido de
# .sql para .sh para poder ler POSTGRES_APP_PASSWORD do ambiente do
# container (ver infra/docker-compose.yml), com o mesmo fallback
# "change_me_in_env" usado nas migrações, para não quebrar ambientes que
# ainda não definem essa variável. Se o valor divergir do já persistido
# (ex.: volume recriado após POSTGRES_APP_PASSWORD mudar), rodar
# `alembic upgrade head` (migração 0013) corrige a senha da role.
set -e

app_password="${POSTGRES_APP_PASSWORD:-change_me_in_env}"
escaped_app_password=$(printf '%s' "$app_password" | sed "s/'/''/g")

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE lordam_app LOGIN PASSWORD '${escaped_app_password}' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    GRANT CONNECT ON DATABASE lordam TO lordam_app;
EOSQL
