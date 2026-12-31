#!/bin/sh
# Atalho para o docker compose de produção, já com o arquivo de segredos.
#   ./infra/scripts/compose.sh ps | logs -f backend | exec backend ...
infra=$(cd "$(dirname "$0")/.." && pwd)
exec docker compose --env-file "$infra/.env.production" -f "$infra/docker-compose.prod.yml" "$@"
