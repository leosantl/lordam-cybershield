import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPKMixin


class Alert(Base, UUIDPKMixin):
    __tablename__ = "alerts"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="aberto")
    event_count: Mapped[int] = mapped_column(Integer, nullable=False)
    window_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # SOAR (ver app/core/detection_rules.py, campo subject_path): NULL para
    # as regras de limiar por tenant inteiro (comportamento original, sem
    # mudanca). Setado quando a regra e avaliada por entidade -- id do
    # usuario ou da api key a que este alerta especifico se refere.
    subject_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # server_default espelha o server_default=now() da migracao (0017): sem
    # ele aqui, o SQLAlchemy ORM envia NULL explicito para esta coluna
    # NOT NULL quando o caller nao define created_at manualmente (mesmo
    # motivo documentado em app/models/security_event.py).
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
