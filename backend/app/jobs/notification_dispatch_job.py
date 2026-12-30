# Fase 4: varre notifications pendentes/falhadas por tenant e tenta
# enviar via SMTP, com ate 3 tentativas e 5 minutos de intervalo minimo
# entre tentativas (ver design, secao "Fluxo de disparo e job de retry").
# Mesmo padrao APScheduler/list_active_tenant_ids() dos jobs de
# deteccao/retencao (Fases 2/3).
import logging
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.notification import Notification
from app.models.tenant import Tenant
from app.services.email_client import build_email_body, send_email
from app.services.tenant_lookup_service import list_active_tenant_ids

logger = logging.getLogger("lordam.notifications")

_RETRYABLE_STATUSES = ("pendente", "falhou")
_MAX_ATTEMPTS = 3
_MIN_RETRY_INTERVAL_MINUTES = 5


def _is_due(notification: Notification, *, now: datetime) -> bool:
    if notification.last_attempt_at is None:
        return True
    elapsed_minutes = (now - notification.last_attempt_at).total_seconds() / 60
    return elapsed_minutes >= _MIN_RETRY_INTERVAL_MINUTES


async def dispatch_pending_notifications_for_tenant(session: AsyncSession, *, tenant_id: str) -> int:
    now = datetime.now(timezone.utc)
    rows = (await session.execute(
        select(Notification, Alert.rule_name, Tenant.name)
        .join(Alert, Alert.id == Notification.alert_id)
        .join(Tenant, Tenant.id == Notification.tenant_id)
        .where(
            Notification.tenant_id == tenant_id,  # defesa em profundidade, alem da RLS -- mesmo padrao
            # de evaluate_rule_for_tenant (app/jobs/detection_job.py), que filtra
            # explicitamente por tenant_id porque o parametro vem de uma iteracao
            # programatica sobre list_active_tenant_ids(), nao do JWT da sessao
            # autenticada (diferente de GET /v1/alerts, que confia soh na RLS).
            Notification.status.in_(_RETRYABLE_STATUSES),
            Notification.retry_count < _MAX_ATTEMPTS,
        )
    )).all()

    sent = 0
    for notification, rule_name, tenant_name in rows:
        if not _is_due(notification, now=now):
            continue
        try:
            body = build_email_body(tenant_name=tenant_name, rule_name=rule_name, event_type=notification.event_type)
            send_email(to=notification.recipient_email, subject=f"[LORDAM CyberShield] Alerta {rule_name}", body=body)
            notification.status = "enviado"
            sent += 1
        except Exception:
            logger.exception("falha ao enviar notificacao %s", notification.id)
            notification.retry_count += 1
            notification.status = "falhou_definitivo" if notification.retry_count >= _MAX_ATTEMPTS else "falhou"
        notification.last_attempt_at = now
        await session.flush()
    return sent


async def run_notification_dispatch_for_all_tenants(session: AsyncSession) -> int:
    processed = 0
    for tenant_id in await list_active_tenant_ids():
        try:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
            processed += await dispatch_pending_notifications_for_tenant(session, tenant_id=tenant_id)
            await session.commit()
        except Exception:
            logger.exception("falha ao processar notificacoes para tenant %s", tenant_id)
            await session.rollback()
    return processed
