# backend/app/api/v1/siem.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.schemas.siem import SiemEventOut, SiemEventsResponse
from app.services.opensearch_client import OpenSearchUnavailableError, search_tenant_events

router = APIRouter(prefix="/v1/siem", tags=["siem"])


@router.get("/events", response_model=SiemEventsResponse)
async def list_events(
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    event_type: str | None = None,
    q: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    user=Depends(get_current_user),
):
    require_permission("audit.read")(user)
    # tenant sempre de user["tenant_id"] (sessao autenticada) -- qualquer
    # "tenant_id" na query string e ignorado, mesma regra nao-negociavel da
    # Fase 1 (ver app/middleware/tenant_context.py).
    try:
        hits, total = await search_tenant_events(
            tenant_id=user["tenant_id"], date_from=date_from, date_to=date_to,
            event_type=event_type, q=q, limit=limit, offset=offset,
        )
    except OpenSearchUnavailableError:
        raise HTTPException(status_code=503, detail="busca indisponivel: opensearch fora do ar")

    items = [
        SiemEventOut(
            id=hit["_id"],
            source=hit["_source"]["source"],
            event_type=hit["_source"].get("event_type") or hit["_source"].get("action", ""),
            created_at=hit["_source"]["created_at"],
            detail=hit["_source"].get("detail"),
        )
        for hit in hits
    ]
    return SiemEventsResponse(items=items, total=total)
