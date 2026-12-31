# backend/app/services/user_service.py
#
# Reativacao de conta suspensa. Desde que a suspensao SOAR passou a bloquear
# o login de verdade, sem este caminho 5 senhas erradas (inclusive de um
# atacante) travavam a conta para sempre.
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.user import User
from app.services.notification_service import enqueue_notification


async def reactivate_user(
    session: AsyncSession, *, tenant_id: str, user_id: uuid.UUID, resolved_by: str | None
) -> User | None:
    user = (await session.execute(
        select(User).where(User.id == user_id, User.tenant_id == tenant_id)
    )).scalar_one_or_none()
    if user is None:
        return None
    user.is_active = True

    # Resolver os alertas dessa conta rearma a protecao: a regra so conta
    # eventos posteriores a resolucao (ver app/jobs/detection_job.py).
    alerts = (await session.execute(
        select(Alert).where(
            Alert.tenant_id == tenant_id,
            Alert.subject_id == str(user.id),
            Alert.status != "resolvido",
        )
    )).scalars().all()
    for alert in alerts:
        alert.status = "resolvido"
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by = resolved_by
        await enqueue_notification(session, alert=alert, event_type="resolvido")
    await session.flush()
    return user
