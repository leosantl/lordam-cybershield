from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.models.alert import Alert
from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts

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

    return DashboardSummaryOut(
        alerts=alerts,
        notifications=NotificationCounts(),
        siem_event_count=0,
        siem_unavailable=False,
    )
