# backend/app/schemas/alert.py
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class AlertOut(BaseModel):
    id: str
    rule_name: str
    status: str
    event_count: int
    window_minutes: int
    first_seen: datetime
    last_seen: datetime
    created_at: datetime
    resolved_at: datetime | None = None
    resolved_by: str | None = None
    last_notification_status: str | None = None


class AlertsResponse(BaseModel):
    items: list[AlertOut]
    total: int


class AlertUpdate(BaseModel):
    # So reconhecido/resolvido sao transicoes validas via API -- "aberto" e
    # so o estado inicial, atribuido pelo job de deteccao.
    status: Literal["reconhecido", "resolvido"]
