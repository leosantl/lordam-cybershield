# backend/app/schemas/siem.py
from datetime import datetime

from pydantic import BaseModel


class SiemEventOut(BaseModel):
    id: str
    source: str  # "audit" | "security"
    event_type: str
    created_at: datetime
    detail: dict | None = None


class SiemEventsResponse(BaseModel):
    items: list[SiemEventOut]
    total: int
