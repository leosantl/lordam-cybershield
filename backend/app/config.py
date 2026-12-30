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
    opensearch_url: str = "http://localhost:9200"
    opensearch_username: str = "admin"
    opensearch_password: str = ""
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 15
    vault_master_key: str
    vault_storage_path: str = "./vault_storage.enc"
    environment: str = "development"

@lru_cache
def get_settings() -> Settings:
    return Settings()
