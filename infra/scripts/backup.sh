#!/usr/bin/env bash
set -euo pipefail
OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"
TIMESTAMP=$(date -u +%Y%m%dT%H%M%SZ)
FILE="$OUT_DIR/lordam_$TIMESTAMP.dump"
docker compose -f infra/docker-compose.yml exec -T db \
  pg_dump -U lordam_owner -d lordam -F custom -f /tmp/backup.dump
docker compose -f infra/docker-compose.yml cp db:/tmp/backup.dump "$FILE"
sha256sum "$FILE" > "$FILE.sha256"
echo "Backup salvo em $FILE"
