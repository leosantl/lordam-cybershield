# Fase 4: conteudo e envio de e-mail de notificacao de alertas, via SMTP
# generico (smtplib, stdlib -- nenhuma dependencia nova). Sem HTML/template
# engine (texto simples, YAGNI do design). STARTTLS e opt-in via
# SMTP_USE_TLS (ver app/config.py) -- fix pos-auditoria de seguranca: a
# versao original nunca negociava TLS, enviando credencial e corpo do
# e-mail sempre em texto claro.
import smtplib
from email.message import EmailMessage

from app.config import get_settings

_EVENT_TEXT = {
    "criado": "foi criado",
    "reconhecido": "foi reconhecido",
    "resolvido": "foi resolvido",
}


def build_email_body(*, tenant_name: str, rule_name: str, event_type: str) -> str:
    settings = get_settings()
    action = _EVENT_TEXT.get(event_type, event_type)
    return (
        f"O alerta da regra '{rule_name}' no tenant {tenant_name} {action}.\n\n"
        f"Acesse {settings.app_base_url}/alertas para mais detalhes."
    )


def send_email(*, to: str, subject: str, body: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
