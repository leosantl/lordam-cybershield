#!/usr/bin/env bash
set -euo pipefail
DUMP_FILE="$1"
sha256sum -c "$DUMP_FILE.sha256"
docker compose -f infra/docker-compose.yml cp "$DUMP_FILE" db:/tmp/restore.dump
docker compose -f infra/docker-compose.yml exec -T db \
  pg_restore -U lordam_owner -d lordam --clean --if-exists /tmp/restore.dump
echo "Restore concluido a partir de $DUMP_FILE"
