#!/bin/sh
# Backup de produção (banco, cofre de MFA e segredos) num único arquivo.
#   sudo ./infra/scripts/backup-prod.sh [pasta-destino]
# O arquivo contém todos os segredos: guarde fora do servidor, criptografado.
set -eu
umask 077
infra=$(cd "$(dirname "$0")/.." && pwd)
compose="$infra/scripts/compose.sh"
dest=${1:-$infra/backups}
mkdir -p "$dest"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

"$compose" exec -T db pg_dump -U lordam_owner -d lordam -Fc > "$work/db.dump"
"$compose" exec -T backend sh -c '[ ! -f /data/vault.enc ] || cat /data/vault.enc' > "$work/vault.enc"
cp "$infra/.env.production" "$work/env.production"

file="$dest/lordam-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
tar -czf "$file" -C "$work" db.dump vault.enc env.production
find "$dest" -name 'lordam-*.tar.gz' -mtime +14 -delete
echo "backup salvo em $file"
