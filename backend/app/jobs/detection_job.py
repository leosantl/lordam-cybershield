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


async def run_detection_for_tenant(session: AsyncSession, *, tenant_id: str) -> None:
    for rule in DETECTION_RULES:
        await evaluate_rule_for_tenant(session, tenant_id=tenant_id, rule=rule)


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
