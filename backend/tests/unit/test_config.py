# backend/tests/unit/test_config.py
from app.config import get_settings, parse_cors_origins

def test_settings_reads_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url_app == "postgresql+asyncpg://u:p@localhost/db"
        assert settings.jwt_secret == "s3cr3t"
    finally:
        # `get_settings` e @lru_cache (singleton por processo): sem este
        # cache_clear(), o Settings construido acima com os valores falsos
        # desta monkeypatch (inclusive VAULT_MASTER_KEY="k", uma chave Fernet
        # invalida) fica em cache e e devolvido para QUALQUER chamada de
        # get_settings() pelo resto do processo pytest -- mesmo depois do
        # monkeypatch reverter as env vars no teardown deste teste. Achado
        # durante a verificacao end-to-end da Task 51 (CI): sem este fix,
        # rodar `pytest tests/unit tests/integration` em um unico processo
        # (como o job `test` do CI faz) corrompe get_settings() para o
        # restante da suite assim que este teste roda, derrubando com 500
        # (Fernet key invalida) todo teste/fixture posterior que chama
        # get_vault_client() -- qualquer rota que passe por
        # /v1/auth/mfa/setup (register/login/mfa fixtures em conftest.py),
        # nao um problema real de rate limit, vault ou login lookup.
        get_settings.cache_clear()

def test_settings_has_opensearch_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.opensearch_url == "http://localhost:9200"
        assert settings.opensearch_username == "admin"
    finally:
        # Mesmo motivo do finally em test_settings_reads_env acima: sem
        # limpar o cache aqui, o Settings com VAULT_MASTER_KEY="k" (invalido)
        # construido por este teste fica em cache para o resto do processo
        # pytest. Rodando `pytest tests/unit tests/integration` (ordem usada
        # pelo CI) isso derruba com ValueError (Fernet key invalida) todo
        # teste/fixture subsequente que chama get_vault_client().
        get_settings.cache_clear()

def test_settings_has_tenant_lookup_url_field(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    monkeypatch.setenv("DATABASE_URL_TENANT_LOOKUP", "postgresql+asyncpg://x:y@localhost/db")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url_tenant_lookup == "postgresql+asyncpg://x:y@localhost/db"
    finally:
        # Ver finally de test_settings_reads_env/test_settings_has_opensearch_defaults
        # acima: sem isso, o Settings cacheado com VAULT_MASTER_KEY="k"
        # (invalido) corrompe get_settings() para o resto do processo pytest.
        get_settings.cache_clear()

def test_settings_has_cors_allowed_origins_default(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    try:
        assert get_settings().cors_allowed_origins == "http://localhost:3000"
    finally:
        get_settings.cache_clear()

def test_parse_cors_origins_splits_trims_and_drops_empty_entries():
    # Achado real (navegador de verdade, nao teste automatizado): sem
    # CORSMiddleware configurado, nenhum navegador deixa o frontend chamar
    # esta API de outra origem. Essa funcao decide exatamente quais origens
    # o CORSMiddleware aceita (ver app/main.py) -- uma entrada mal
    # formatada (espaco sobrando, virgula dupla) geraria uma origem que
    # nunca bate com o header Origin real do navegador.
    assert parse_cors_origins("http://localhost:3000") == ["http://localhost:3000"]
    assert parse_cors_origins("https://a.example.com, https://b.example.com") == [
        "https://a.example.com", "https://b.example.com",
    ]
    assert parse_cors_origins("https://a.example.com,,https://b.example.com,") == [
        "https://a.example.com", "https://b.example.com",
    ]
    assert parse_cors_origins("") == []

def test_settings_has_smtp_and_app_base_url_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.smtp_host == "localhost"
        assert settings.smtp_port == 1025
        assert settings.smtp_from == "alerts@lordam.local"
        assert settings.app_base_url == "http://localhost:3000"
    finally:
        # Ver finally de test_settings_reads_env/test_settings_has_opensearch_defaults
        # acima: sem isso, o Settings cacheado com VAULT_MASTER_KEY="k"
        # (invalido) corrompe get_settings() para o resto do processo pytest.
        get_settings.cache_clear()
