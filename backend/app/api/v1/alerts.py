# backend/app/api/v1/alerts.py
#
# Task 13 (Fase 3): GET /v1/alerts -- lista alertas do tenant da sessao.
# Protegida por "audit.read" (reaproveitada -- ver decisao de design no
# plano da Fase 3): e uma leitura, nao uma acao de gestao de ciclo de vida
# (essa fica sob "alerts.manage", usada no PATCH). Nao filtra por tenant_id
# explicitamente na query: confia inteiramente em RLS, mesmo padrao ja
# usado em GET /v1/audit-logs e GET /v1/api-keys.
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.models.alert import Alert
from app.models.notification import Notification
from app.schemas.alert import AlertOut, AlertsResponse, AlertUpdate
from app.services.notification_service import enqueue_notification

router = APIRouter(prefix="/v1/alerts", tags=["alerts"])


def _to_out(a: Alert, *, last_notification_status: str | None = None) -> AlertOut:
    return AlertOut(
        id=str(a.id), rule_name=a.rule_name, status=a.status, event_count=a.event_count,
        window_minutes=a.window_minutes, first_seen=a.first_seen, last_seen=a.last_seen,
        created_at=a.created_at, resolved_at=a.resolved_at,
        resolved_by=str(a.resolved_by) if a.resolved_by else None,
        last_notification_status=last_notification_status,
    )


async def _latest_notification_status_by_alert(db: AsyncSession, *, alert_ids: list) -> dict:
    if not alert_ids:
        return {}
    rows = (await db.execute(
        select(Notification.alert_id, Notification.status)
        .where(Notification.alert_id.in_(alert_ids))
        .distinct(Notification.alert_id)
        .order_by(Notification.alert_id, Notification.created_at.desc())
    )).all()
    return {r[0]: r[1] for r in rows}


@router.get("", response_model=AlertsResponse)
async def list_alerts(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    rows = (await db.execute(select(Alert).order_by(Alert.last_seen.desc()))).scalars().all()  # RLS restringe ao tenant da sessao
    status_by_alert = await _latest_notification_status_by_alert(db, alert_ids=[a.id for a in rows])
    return AlertsResponse(
        items=[_to_out(a, last_notification_status=status_by_alert.get(a.id)) for a in rows],
        total=len(rows),
    )


@router.patch("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: str, payload: AlertUpdate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    require_permission("alerts.manage")(user)
    # Filtro explicito por id E tenant_id, alem da RLS -- mesmo padrao de
    # defesa em profundidade de revoke_api_key (app/services/api_key_service.py):
    # um id de alerta de OUTRO tenant retorna 404, nunca 403, para nao
    # revelar sua existencia.
    alert = (await db.execute(
        select(Alert).where(Alert.id == alert_id, Alert.tenant_id == user["tenant_id"])
    )).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="alerta nao encontrado")

    status_changed = alert.status != payload.status
    alert.status = payload.status
    if payload.status == "resolvido":
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by = user["user_id"]
    if status_changed:
        # event_type == novo status ("reconhecido"/"resolvido") -- ver
        # design, secao "Fluxo de disparo". Sem mudanca real de status, sem
        # enqueue (ex.: PATCH repetido com o mesmo status).
        await enqueue_notification(db, alert=alert, event_type=payload.status)
    await db.flush()
    return _to_out(alert)
