import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.config import get_settings


def _set_base_settings(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")


class _RecordingWebhookServer:
    # Servidor HTTP real (nao um mock de httpx) rodando numa thread local,
    # para verificar de fato o POST que send_slack_alert manda -- mesmo
    # espirito de usar servicos reais (Postgres/OpenSearch/Vault) em vez de
    # mocks sempre que viavel, ja estabelecido no resto da suite.
    def __init__(self):
        self.requests: list[dict] = []
        recorded = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                recorded.append({"path": self.path, "json": json.loads(body)})
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args):
                pass

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}/webhook"

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()


@pytest.mark.asyncio
async def test_send_slack_alert_posts_text_to_configured_webhook(monkeypatch):
    from app.services.slack_notifier import send_slack_alert

    _set_base_settings(monkeypatch)
    with _RecordingWebhookServer() as server:
        monkeypatch.setenv("SLACK_WEBHOOK_URL", server.url)
        get_settings.cache_clear()
        try:
            await send_slack_alert("🚨 teste de alerta critico")
        finally:
            get_settings.cache_clear()

        assert len(server.requests) == 1
        assert server.requests[0]["json"] == {"text": "🚨 teste de alerta critico"}


@pytest.mark.asyncio
async def test_send_slack_alert_is_noop_when_not_configured(monkeypatch):
    from app.services.slack_notifier import send_slack_alert

    _set_base_settings(monkeypatch)
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    get_settings.cache_clear()
    try:
        # Nao deve levantar excecao nem tentar nenhuma chamada de rede --
        # so retorna, silenciosamente, quando SLACK_WEBHOOK_URL esta vazio.
        await send_slack_alert("nao deveria ir a lugar nenhum")
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_send_slack_alert_swallows_errors_when_webhook_unreachable(monkeypatch):
    # Mesmo principio de write_security_event (best-effort): uma falha ao
    # notificar o Slack (aqui, uma porta que nao aceita conexao nenhuma)
    # nunca pode propagar e derrubar a acao SOAR que a chama.
    from app.services.slack_notifier import send_slack_alert

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "http://127.0.0.1:1/webhook-que-nao-existe")
    get_settings.cache_clear()
    try:
        await send_slack_alert("nao deve propagar excecao")
    finally:
        get_settings.cache_clear()
