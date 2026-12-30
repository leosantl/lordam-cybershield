import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.detection_rules import DetectionRule
from app.models.alert import Alert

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

    alert = Alert(
        tenant_id=tenant_id, rule_name=rule.rule_name, status="aberto", event_count=count,
        window_minutes=rule.window_minutes, first_seen=datetime.now(timezone.utc), last_seen=datetime.now(timezone.utc),
    )
    session.add(alert)
    await session.flush()
    return alert
