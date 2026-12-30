from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.models.alert import Alert
from app.models.notification import Notification
from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts
from app.services.opensearch_client import OpenSearchUnavailableError, search_tenant_events

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
async def get_summary(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    desde = datetime.now(timezone.utc) - timedelta(hours=24)

    # RLS restringe ao tenant da sessao, mesmo padrao de GET /v1/alerts --
    # sem filtro explicito de tenant_id.
    alert_rows = (await db.execute(
        select(Alert.status, func.count()).where(Alert.created_at >= desde).group_by(Alert.status)
    )).all()
    alerts = AlertCounts(**{status: count for status, count in alert_rows})

    notification_rows = (await db.execute(
        select(Notification.status, func.count()).where(Notification.created_at >= desde).group_by(Notification.status)
    )).all()
    notifications = NotificationCounts(**{status: count for status, count in notification_rows})

    try:
        _, siem_event_count = await search_tenant_events(tenant_id=user["tenant_id"], date_from=desde, limit=0)
        siem_unavailable = False
    except OpenSearchUnavailableError:
        siem_event_count = None
        siem_unavailable = True

    return DashboardSummaryOut(
        alerts=alerts,
        notifications=notifications,
        siem_event_count=siem_event_count,
        siem_unavailable=siem_unavailable,
    )
