from app.config import get_settings


def _set_base_settings(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")


def test_build_email_body_includes_tenant_rule_and_link(monkeypatch):
    from app.services.email_client import build_email_body

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("APP_BASE_URL", "https://app.example.com")
    get_settings.cache_clear()
    try:
        body = build_email_body(tenant_name="Acme", rule_name="auth.login_failed.burst", event_type="criado")
        assert "Acme" in body
        assert "auth.login_failed.burst" in body
        assert "https://app.example.com/alertas" in body
    finally:
        get_settings.cache_clear()


def test_build_email_body_text_differs_per_event_type(monkeypatch):
    from app.services.email_client import build_email_body

    _set_base_settings(monkeypatch)
    get_settings.cache_clear()
    try:
        criado = build_email_body(tenant_name="Acme", rule_name="r", event_type="criado")
        reconhecido = build_email_body(tenant_name="Acme", rule_name="r", event_type="reconhecido")
        resolvido = build_email_body(tenant_name="Acme", rule_name="r", event_type="resolvido")
        assert len({criado, reconhecido, resolvido}) == 3
    finally:
        get_settings.cache_clear()
