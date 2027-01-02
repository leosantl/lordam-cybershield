#!/bin/sh
# Instala ou atualiza o LORDAM CyberShield nesta máquina (Ubuntu, como root).
#   sudo ./infra/scripts/deploy.sh
# Sem perguntas:
#   sudo DOMAIN=app.exemplo.com ACME_EMAIL=voce@exemplo.com ./infra/scripts/deploy.sh
set -eu

infra=$(cd "$(dirname "$0")/.." && pwd)
env_file="$infra/.env.production"
compose="$infra/scripts/compose.sh"

die() { echo "ERRO: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "rode como root (sudo)."

# Antes de alterar qualquer coisa: esta máquina já está em uso por outro sistema?
gateway_ativo=
if command -v docker >/dev/null 2>&1; then
  docker info >/dev/null 2>&1 || die "o Docker está instalado, mas não responde. Nada foi alterado."
  projeto="label=com.docker.compose.project=lordam"
  # O 'up --remove-orphans' abaixo apagaria containers de outro projeto "lordam".
  alheios=$(docker ps -a --filter "$projeto" \
    --format '{{.Names}} ({{.Label "com.docker.compose.project.config_files"}})' |
    grep -vF "($infra/docker-compose.prod.yml)" || true)
  [ -z "$alheios" ] || die "já existem containers de um projeto Docker chamado \"lordam\" instalado de outro lugar:
$alheios
Nada foi alterado. Se for este mesmo sistema, rode o deploy.sh da pasta original."
  gateway_ativo=$(docker ps -q --filter "$projeto" --filter label=com.docker.compose.service=gateway)
fi
# Numa atualização, quem ocupa as portas é o nosso próprio gateway.
if [ -z "$gateway_ativo" ]; then
  command -v ss >/dev/null 2>&1 || die "falta o comando 'ss' (apt-get install iproute2). Nada foi alterado."
  ocupadas=$(ss -Hltnp '( sport = :80 or sport = :443 )') || die "não foi possível verificar as portas 80 e 443. Nada foi alterado."
  [ -z "$ocupadas" ] || die "as portas 80 e/ou 443 já estão em uso por outro programa:
$ocupadas
Nada foi alterado. Use uma máquina separada para o LORDAM CyberShield."
fi

if ! command -v curl >/dev/null 2>&1 || ! command -v openssl >/dev/null 2>&1; then
  apt-get update
  apt-get install -y curl openssl
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "==> Instalando o Docker"
  apt-get update
  apt-get install -y docker.io docker-compose-v2 docker-buildx
fi
docker compose version >/dev/null 2>&1 || die "falta o 'docker compose' (pacote docker-compose-v2)."

if [ ! -f "$env_file" ]; then
  DOMAIN=${DOMAIN:-}
  ACME_EMAIL=${ACME_EMAIL:-}
  while [ -z "$DOMAIN" ]; do printf 'Domínio do sistema (ex.: app.suaempresa.com.br): '; read -r DOMAIN; done
  case "$DOMAIN" in *:*|*/*|*" "*) die "informe só o domínio, sem https:// nem barras." ;; esac
  while [ -z "$ACME_EMAIL" ]; do printf 'E-mail para avisos do certificado HTTPS: '; read -r ACME_EMAIL; done

  umask 077
  secret() { openssl rand -hex 24; }
  cat > "$env_file" <<ENV
# Gerado por deploy.sh. Contém todos os segredos: guarde uma cópia FORA deste
# servidor. Sem VAULT_MASTER_KEY ninguém consegue passar pelo MFA.
DOMAIN=$DOMAIN
ACME_EMAIL=$ACME_EMAIL
POSTGRES_OWNER_PASSWORD=$(secret)
POSTGRES_APP_PASSWORD=$(secret)
POSTGRES_LOGIN_LOOKUP_PASSWORD=$(secret)
POSTGRES_API_KEY_LOOKUP_PASSWORD=$(secret)
POSTGRES_RETENTION_LOOKUP_PASSWORD=$(secret)
POSTGRES_TENANT_LOOKUP_PASSWORD=$(secret)
JWT_SECRET=$(secret)$(secret)
VAULT_MASTER_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
OPENSEARCH_ADMIN_PASSWORD=Os-$(secret)-A9

# Minutos até pedir login de novo.
JWT_ACCESS_TOKEN_MINUTES=15
# true permite que qualquer visitante crie uma empresa pela API.
ALLOW_PUBLIC_REGISTRATION=false

# E-mail dos alertas (preencha e rode o deploy.sh de novo).
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=alertas@$DOMAIN
SMTP_USE_TLS=true
# Webhook do Slack para alertas críticos (opcional).
SLACK_WEBHOOK_URL=
ENV
  echo "==> Segredos gerados em $env_file"
fi

DOMAIN=$(sed -n 's/^DOMAIN=//p' "$env_file")

# Exigência do OpenSearch.
if [ "$(sysctl -n vm.max_map_count 2>/dev/null || echo 0)" -lt 262144 ]; then
  if sysctl -w vm.max_map_count=262144 >/dev/null 2>&1; then
    echo "vm.max_map_count=262144" > /etc/sysctl.d/99-lordam.conf
  else
    echo "AVISO: não foi possível ajustar vm.max_map_count." >&2
  fi
fi

getent hosts "$DOMAIN" >/dev/null 2>&1 ||
  echo "AVISO: $DOMAIN ainda não resolve no DNS; o certificado HTTPS só sai depois." >&2

echo "==> Construindo e subindo os serviços (a primeira vez leva alguns minutos)"
"$compose" up -d --build --remove-orphans

echo "==> Aguardando o sistema responder"
tries=0
until curl -fsk --noproxy '*' --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/readyz" >/dev/null 2>&1; do
  tries=$((tries + 1))
  if [ "$tries" -ge 60 ]; then
    "$compose" ps
    die "o sistema não respondeu. Veja: $compose logs"
  fi
  sleep 5
done

if ! curl -fs --noproxy '*' --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/readyz" >/dev/null 2>&1; then
  echo "AVISO: o certificado HTTPS ainda não é válido. Confira o DNS e as portas 80/443," >&2
  echo "       e veja: $compose logs gateway" >&2
fi

cat <<FIM

Pronto: https://$DOMAIN

Para criar a primeira empresa e o administrador:
  sudo $compose exec backend python -m app.scripts.manage create-tenant \\
       --name "Nome da empresa" --email voce@suaempresa.com
FIM
