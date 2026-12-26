# backend/app/config.py
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url_owner: str = ""
    database_url_app: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 15
    vault_master_key: str
    vault_storage_path: str = "./vault_storage.enc"
    environment: str = "development"

@lru_cache
def get_settings() -> Settings:
    return Settings()
