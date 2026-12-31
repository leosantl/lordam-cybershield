import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.detection_rules import DETECTION_RULES, DetectionRule
from app.models.alert import Alert
from app.services.notification_service import enqueue_notification
from app.services.tenant_lookup_service import list_active_tenant_ids

logger = logging.getLogger("lordam.detection")

_OPEN_STATUSES = ("aberto", "reconhecido")


async def evaluate_rule_for_tenant(session: AsyncSession, *, tenant_id: str, rule: DetectionRule) -> Alert | None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=rule.window_minutes)
    count = (await session.execute(
        text("SELECT count(*) FROM security_events WHERE tenant_id = :t AND event_type = :e AND created_at > :cutoff"),
        {"t": tenant_id, "e": rule.event_type, "cutoff": cutoff},
    )).scalar()

    if count < rule.threshold:
        return None

    now = datetime.now(timezone.utc)
    existing = (await session.execute(
        select(Alert).where(
            Alert.tenant_id == tenant_id,
            Alert.rule_name == rule.rule_name,
            Alert.status.in_(_OPEN_STATUSES),
        )
    )).scalars().first()
    if existing is not None:
        existing.event_count = count
        existing.last_seen = now
        await session.flush()
        return existing

    alert = Alert(
        tenant_id=tenant_id, rule_name=rule.rule_name, status="aberto", event_count=count,
        window_minutes=rule.window_minutes, first_seen=now, last_seen=now,
    )
    session.add(alert)
    await session.flush()
    await enqueue_notification(session, alert=alert, event_type="criado")
    return alert


async def evaluate_rule_for_tenant_per_subject(session: AsyncSession, *, tenant_id: str, rule: DetectionRule) -> list[Alert]:
    # SOAR (ver app/core/detection_rules.py, campo subject_path): mesma
    # logica de evaluate_rule_for_tenant acima, so que agrupada por
    # detail->>subject_path em vez de por tenant inteiro -- cada entidade
    # (usuario, api key) que sozinha atinge o limiar vira seu proprio
    # Alert, com acao (rule.action) disparada uma unica vez, na criacao.
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=rule.window_minutes)
    rows = (await session.execute(
        text(
            "SELECT detail->>:path AS subject_id, count(*) AS c "
            "FROM security_events e "
            "WHERE tenant_id = :t AND event_type = :e AND created_at > :cutoff "
            "AND detail->>:path IS NOT NULL "
            # Eventos anteriores a ultima resolucao do alerta dessa entidade
            # ja foram tratados: sem isso, reativar uma conta e o proximo
            # ciclo do job a suspendia de novo pelos mesmos eventos.
            "AND NOT EXISTS (SELECT 1 FROM alerts a WHERE a.tenant_id = e.tenant_id "
            "AND a.rule_name = :rule AND a.subject_id = e.detail->>:path "
            "AND a.resolved_at >= e.created_at) "
            "GROUP BY detail->>:path "
            "HAVING count(*) >= :threshold"
        ),
        {"rule": rule.rule_name, "path": rule.subject_path, "t": tenant_id, "e": rule.event_type, "cutoff": cutoff, "threshold": rule.threshold},
    )).all()

    now = datetime.now(timezone.utc)
    alerts: list[Alert] = []
    for subject_id, count in rows:
        existing = (await session.execute(
            select(Alert).where(
                Alert.tenant_id == tenant_id,
                Alert.rule_name == rule.rule_name,
                Alert.subject_id == subject_id,
                Alert.status.in_(_OPEN_STATUSES),
            )
        )).scalars().first()
        if existing is not None:
            existing.event_count = count
            existing.last_seen = now
            await session.flush()
            alerts.append(existing)
            continue

        alert = Alert(
            tenant_id=tenant_id, rule_name=rule.rule_name, status="aberto", event_count=count,
            window_minutes=rule.window_minutes, first_seen=now, last_seen=now, subject_id=subject_id,
        )
        session.add(alert)
        await session.flush()
        await enqueue_notification(session, alert=alert, event_type="criado")
        if rule.action is not None:
            await rule.action(session, tenant_id=tenant_id, subject_id=subject_id)
        alerts.append(alert)
    return alerts


async def run_detection_for_tenant(session: AsyncSession, *, tenant_id: str) -> None:
    for rule in DETECTION_RULES:
        if rule.subject_path is None:
            await evaluate_rule_for_tenant(session, tenant_id=tenant_id, rule=rule)
        else:
            await evaluate_rule_for_tenant_per_subject(session, tenant_id=tenant_id, rule=rule)


async def run_detection_for_all_tenants(session: AsyncSession) -> int:
    processed = 0
    for tenant_id in await list_active_tenant_ids():
        try:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
            await run_detection_for_tenant(session, tenant_id=tenant_id)
            await session.commit()
            processed += 1
        except Exception:
            logger.exception("falha ao avaliar regras de deteccao para tenant %s", tenant_id)
            await session.rollback()
    return processed
