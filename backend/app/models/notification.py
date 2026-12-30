import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPKMixin


class Notification(Base, UUIDPKMixin):
    __tablename__ = "notifications"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    # server_default espelha o default da migracao (0019): sem ele aqui, o
    # SQLAlchemy ORM envia NULL explicito para esta coluna NOT NULL quando o
    # caller (enqueue_notification) nao define status manualmente -- mesmo
    # motivo documentado em app/models/alert.py sobre created_at.
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pendente")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
