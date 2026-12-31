# backend/app/services/slack_notifier.py
#
# Alerta critico sob demanda, para as duas acoes SOAR (ver
# app/core/soar_actions.py). O e-mail (Fase 4) so sai no proximo ciclo do
# job de despacho (ate 2 minutos, ver app/jobs/scheduler.py) e exige que
# alguem abra a caixa de entrada -- para quem e a unica pessoa de plantao,
# isso nao avisa a tempo. Um Incoming Webhook do Slack chega como push
# imediato no celular.
#
# Best-effort, mesmo padrao de write_security_event
# (app/core/security_events.py): falha ao notificar o Slack (rede fora,
# URL mal configurada) nunca pode impedir a acao de seguranca em si
# (suspender o usuario / revogar a chave) -- perder o aviso e aceitavel,
# perder a resposta automatica nao e.
import logging

import httpx

from app.config import get_settings

logger = logging.getLogger("lordam.slack_notifier")


async def send_slack_alert(text: str) -> None:
    settings = get_settings()
    if not settings.slack_webhook_url:
        return
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.post(settings.slack_webhook_url, json={"text": text})
            response.raise_for_status()
    except Exception:
        logger.exception("falha ao enviar alerta para o webhook do Slack")
