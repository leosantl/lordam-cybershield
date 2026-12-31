# backend/app/config.py
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_REPO_ROOT_ENV_FILE, extra="ignore")

    database_url_owner: str = ""
    database_url_app: str
    # Role minima e dedicada (lordam_login_lookup, Task 30 follow-up de
    # seguranca): usada SOMENTE para o lookup de usuario por e-mail na
    # etapa 1 do login, antes do tenant_id ser conhecido. Ver
    # alembic/versions/0012_login_lookup_role.py e app/database.py.
    database_url_login_lookup: str = ""
    # Role minima e dedicada (lordam_api_key_lookup, issue #4): usada SOMENTE
    # para localizar uma ApiKey pelo hash antes do tenant_id ser conhecido
    # (mesmo motivo de database_url_login_lookup acima). Ver
    # alembic/versions/0014_api_key_lookup_role.py e app/database.py.
    database_url_api_key_lookup: str = ""
    # Role minima e dedicada (lordam_retention_lookup, fix pos-Fase-2):
    # usada SOMENTE pelo job de retencao para descobrir quais politicas de
    # retencao existem antes de app.current_tenant_id ser conhecido (mesmo
    # motivo de database_url_login_lookup/database_url_api_key_lookup
    # acima). Ver alembic/versions/0016_retention_lookup_role.py e
    # app/database.py.
    database_url_retention_lookup: str = ""
    # Role minima e dedicada (lordam_tenant_lookup, Fase 3): usada SOMENTE
    # pelo job de deteccao para descobrir quais tenants estao ativos ANTES
    # de app.current_tenant_id estar setado (mesmo motivo de
    # database_url_login_lookup/database_url_api_key_lookup acima). Ver
    # alembic/versions/0018_tenant_lookup_role.py e app/database.py.
    database_url_tenant_lookup: str = ""
    # SMTP generico para o envio de e-mails de notificacao de alertas (Fase
    # 4, ver app/services/email_client.py e
    # app/jobs/notification_dispatch_job.py). Defaults seguros (apontam para
    # um SMTP de desenvolvimento local, ex. MailHog) para nao quebrar
    # Settings() em ambientes/CI que ainda nao definem essas env vars --
    # diferente das roles de banco minimas acima, SMTP nunca e usado antes
    # de app.current_tenant_id estar setado, entao nao ha problema de "ovo e
    # galinha" aqui.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "alerts@lordam.local"
    # Fix pos-auditoria de seguranca: o envio original nunca negociava TLS,
    # sempre em texto claro -- credencial SMTP e corpo do e-mail incluidos.
    # Default False para nao quebrar o MailHog de desenvolvimento local
    # (localhost:1025), que normalmente nao fala STARTTLS; qualquer ambiente
    # real deve setar SMTP_USE_TLS=true.
    smtp_use_tls: bool = False
    # Usado para montar o link ${APP_BASE_URL}/alertas no corpo do e-mail de
    # notificacao (Fase 4) -- string simples, sem role de banco.
    app_base_url: str = "http://localhost:3000"
    opensearch_url: str = "http://localhost:9200"
    opensearch_username: str = "admin"
    opensearch_password: str = ""
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 15
    vault_master_key: str
    vault_storage_path: str = "./vault_storage.enc"
    # Fix pos-auditoria de arquitetura: o cofre de segredos (MFA TOTP, ver
    # app/services/vault_client.py) era um unico arquivo Fernet local desde
    # a Fase 1, documentado desde entao como "stopgap". "file" preserva
    # esse comportamento (default, nao quebra nenhum ambiente existente);
    # "hashicorp" usa um HashiCorp Vault real via API KV v2 (vault_addr/
    # vault_token/vault_mount_point abaixo), a opcao recomendada para
    # producao.
    vault_backend: str = "file"
    vault_addr: str = "http://localhost:8200"
    vault_token: str = ""
    vault_mount_point: str = "secret"
    environment: str = "development"
    # Webhook do Slack (Incoming Webhook, ver
    # https://api.slack.com/messaging/webhooks) para alertas criticos --
    # as duas acoes SOAR (ver app/core/soar_actions.py), que ja representam
    # algo grave o suficiente para o sistema agir sozinho. Diferente do
    # e-mail (Fase 4), que so sai no proximo ciclo do job de despacho (ate
    # 2 minutos, ver app/jobs/scheduler.py), isso chega como push imediato
    # -- pensado para quem e a unica pessoa de plantao e nao fica o dia
    # inteiro com a caixa de entrada aberta. Vazio (default) desativa o
    # envio, mesmo padrao de smtp_* acima: nao quebra ambientes/CI que
    # ainda nao configuraram isso.
    slack_webhook_url: str = ""
    # Origens liberadas para CORS (separadas por virgula) -- achado real,
    # verificado num navegador de verdade (nao um teste automatizado): sem
    # isso, NENHUM navegador deixa o frontend (outra origem, ex.
    # localhost:3000) chamar esta API (localhost:8000), porque nao existe
    # nenhum proxy reverso ligando os dois sob o mesmo dominio (ver
    # infra/docker-compose.yml, que nao sobe nem frontend nem backend, e o
    # gateway/Traefik la dentro nao tem nenhuma rota configurada). Default
    # cobre o `npm run dev`/`npm start` local do frontend; producao real
    # deve setar CORS_ALLOWED_ORIGINS com o(s) dominio(s) publicados.
    cors_allowed_origins: str = "http://localhost:3000"
    # Cadastro aberto de novas empresas (POST /v1/auth/register). Sem valor
    # explicito: aberto em desenvolvimento, FECHADO em producao -- la as
    # empresas sao criadas pelo operador (app/scripts/manage.py).
    allow_public_registration: bool | None = None

    @property
    def registration_open(self) -> bool:
        if self.allow_public_registration is not None:
            return self.allow_public_registration
        return self.environment != "production"

@lru_cache
def get_settings() -> Settings:
    return Settings()


def check_production_secrets(settings: Settings) -> None:
    # As migracoes criam as roles do banco com "change_me_in_env" quando a
    # variavel nao e definida, e este repositorio e publico: subir producao
    # com esses valores equivale a subir sem senha.
    if settings.environment != "production":
        return
    weak = [
        name for name in (
            "database_url_app", "database_url_login_lookup", "database_url_api_key_lookup",
            "database_url_retention_lookup", "database_url_tenant_lookup",
        )
        if not getattr(settings, name) or "change_me" in getattr(settings, name).lower()
    ]
    if len(settings.jwt_secret) < 32 or "change_me" in settings.jwt_secret.lower():
        weak.append("jwt_secret")
    if "change_me" in settings.vault_master_key.lower():
        weak.append("vault_master_key")
    if weak:
        raise RuntimeError(
            "ENVIRONMENT=production com segredos ausentes ou padrao: " + ", ".join(weak)
        )


def parse_cors_origins(raw: str) -> list[str]:
    # app/main.py chama isto sobre settings.cors_allowed_origins.
    # Filtra entradas vazias (virgula sobrando, trailing comma) e tira
    # espaco em volta, para nao gerar uma origem invalida tipo "" ou
    # " https://x.com" que o CORSMiddleware nunca bateria com o header
    # Origin real do navegador.
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
