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


def test_send_email_uses_starttls_when_enabled(monkeypatch):
    # Achado da auditoria: envio original nunca negociava TLS, sempre em
    # texto claro (credencial SMTP e corpo do e-mail incluidos). SMTP_USE_TLS
    # e opt-in (default False, ver config.py) para nao quebrar o MailHog de
    # desenvolvimento local, que normalmente nao fala STARTTLS.
    from unittest.mock import MagicMock

    import app.services.email_client as mod

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-pass")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    get_settings.cache_clear()

    smtp_instance = MagicMock()
    smtp_instance.__enter__.return_value = smtp_instance
    smtp_cls = MagicMock(return_value=smtp_instance)
    monkeypatch.setattr(mod.smtplib, "SMTP", smtp_cls)

    try:
        mod.send_email(to="dest@example.com", subject="Assunto", body="Corpo")

        smtp_instance.starttls.assert_called_once()
        # starttls precisa vir ANTES do login, senao a senha ainda viaja em
        # texto claro no primeiro comando SMTP depois de EHLO.
        order = [c[0] for c in smtp_instance.method_calls]
        assert order.index("starttls") < order.index("login")
    finally:
        get_settings.cache_clear()


def test_send_email_skips_starttls_when_disabled_by_default(monkeypatch):
    from unittest.mock import MagicMock

    import app.services.email_client as mod

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_PORT", "1025")
    get_settings.cache_clear()

    smtp_instance = MagicMock()
    smtp_instance.__enter__.return_value = smtp_instance
    smtp_cls = MagicMock(return_value=smtp_instance)
    monkeypatch.setattr(mod.smtplib, "SMTP", smtp_cls)

    try:
        mod.send_email(to="dest@example.com", subject="Assunto", body="Corpo")
        smtp_instance.starttls.assert_not_called()
    finally:
        get_settings.cache_clear()


def test_send_email_uses_configured_smtp_host_and_sends_message(monkeypatch):
    from unittest.mock import MagicMock

    import app.services.email_client as mod

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "2525")
    monkeypatch.setenv("SMTP_USER", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-pass")
    monkeypatch.setenv("SMTP_FROM", "alerts@lordam.local")
    get_settings.cache_clear()

    smtp_instance = MagicMock()
    smtp_instance.__enter__.return_value = smtp_instance
    smtp_cls = MagicMock(return_value=smtp_instance)
    monkeypatch.setattr(mod.smtplib, "SMTP", smtp_cls)

    try:
        mod.send_email(to="dest@example.com", subject="Assunto", body="Corpo")

        smtp_cls.assert_called_once_with("smtp.example.com", 2525, timeout=10)
        smtp_instance.login.assert_called_once_with("smtp-user", "smtp-pass")
        smtp_instance.send_message.assert_called_once()
        sent_msg = smtp_instance.send_message.call_args[0][0]
        assert sent_msg["To"] == "dest@example.com"
        assert sent_msg["From"] == "alerts@lordam.local"
        assert sent_msg["Subject"] == "Assunto"
    finally:
        get_settings.cache_clear()
