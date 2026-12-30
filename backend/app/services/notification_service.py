# backend/app/services/notification_service.py
#
# Fase 4: resolve os destinatarios de notificacao de um alerta (mesmos
# papeis com "alerts.manage", ver app/core/rbac.py) e enfileira uma
# Notification por destinatario. Sem role de banco nova: ao contrario dos
# lookups das Fases 2/3, sempre roda dentro de uma sessao que JA esta no
# contexto de tenant certo (ver Premissa no cabecalho do plano) -- RLS
# restringe normalmente, mesmo padrao de GET /v1/users.
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.notification import Notification
from app.models.rbac import Role
from app.models.user import User
from app.models.user_role import UserRole

_RECIPIENT_ROLES = ("administrador", "analista")


async def list_alert_recipient_emails(session: AsyncSession) -> list[str]:
    rows = (await session.execute(
        select(User.email)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name.in_(_RECIPIENT_ROLES))
        .distinct()
    )).scalars().all()
    return list(rows)


async def enqueue_notification(session: AsyncSession, *, alert: Alert, event_type: str) -> list[Notification]:
    emails = await list_alert_recipient_emails(session)
    notifications = [
        Notification(tenant_id=alert.tenant_id, alert_id=alert.id, recipient_email=email, event_type=event_type)
        for email in emails
    ]
    session.add_all(notifications)
    await session.flush()
    return notifications
