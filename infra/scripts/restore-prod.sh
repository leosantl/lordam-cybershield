#!/bin/sh
# Restaura um backup de backup-prod.sh. SUBSTITUI o banco e o cofre atuais.
#   sudo ./infra/scripts/restore-prod.sh caminho/lordam-<data>.tar.gz
set -eu
umask 077
[ $# -eq 1 ] && [ -f "$1" ] || { echo "uso: $0 <arquivo.tar.gz>" >&2; exit 1; }
infra=$(cd "$(dirname "$0")/.." && pwd)
compose="$infra/scripts/compose.sh"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar -xzf "$1" -C "$work"

printf 'Isto substitui os dados atuais pelos do backup. Digite RESTAURAR: '
read -r answer
[ "$answer" = RESTAURAR ] || { echo "cancelado"; exit 1; }

# Os segredos precisam ser os do backup (a chave abre o cofre de MFA).
if [ -f "$infra/.env.production" ]; then
  cp "$infra/.env.production" "$infra/.env.production.antes-da-restauracao"
fi
cp "$work/env.production" "$infra/.env.production"

"$compose" down
docker volume rm -f lordam_db_data >/dev/null
"$compose" up -d db
until "$compose" exec -T db pg_isready -q -h 127.0.0.1 -U lordam_owner -d lordam; do sleep 2; done
"$compose" run --rm --build migrate   # recria os papéis e o esquema
"$compose" exec -T db pg_restore -U lordam_owner -d lordam \
  --clean --if-exists --single-transaction < "$work/db.dump"
if [ -s "$work/vault.enc" ]; then
  "$compose" run --rm --no-deps -T backend sh -c 'cat > /data/vault.enc' < "$work/vault.enc"
fi
"$compose" build
# O índice de busca não está no backup: é reconstruído a partir do banco.
"$compose" run --rm -T backend python -m app.scripts.manage reindex-search
"$compose" up -d
echo "restauração concluída"
