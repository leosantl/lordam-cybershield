from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
async def get_summary(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    return DashboardSummaryOut(
        alerts=AlertCounts(),
        notifications=NotificationCounts(),
        siem_event_count=0,
        siem_unavailable=False,
    )
