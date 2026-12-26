# backend/tests/unit/test_config.py
import os
from app.config import get_settings

def test_settings_reads_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.database_url_app == "postgresql+asyncpg://u:p@localhost/db"
    assert settings.jwt_secret == "s3cr3t"
