# backend/app/schemas/dashboard.py
from pydantic import BaseModel, ConfigDict


class AlertCounts(BaseModel):
    # extra="forbid": um status inesperado deve quebrar visivelmente (ver
    # Secao 0 do plano), nunca ser descartado em silencio -- comportamento
    # padrao do Pydantic v2 e extra="ignore", entao isto precisa ser
    # explicito.
    model_config = ConfigDict(extra="forbid")

    aberto: int = 0
    reconhecido: int = 0
    resolvido: int = 0


class NotificationCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pendente: int = 0
    enviado: int = 0
    falhou: int = 0
    falhou_definitivo: int = 0


class DashboardSummaryOut(BaseModel):
    period_hours: int = 24
    alerts: AlertCounts
    notifications: NotificationCounts
    siem_event_count: int | None
    siem_unavailable: bool = False
