import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPKMixin


class SecurityEvent(Base, UUIDPKMixin):
    __tablename__ = "security_events"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # String, nao INET -- ver "Premissas" do plano (TestClient usa host literal "testclient").
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    # server_default espelha o server_default=now() ja declarado na migracao
    # (0015): sem ele aqui, o SQLAlchemy ORM envia NULL explicito para esta
    # coluna NOT NULL quando o caller (ex.: o teste de isolamento desta Task,
    # ou write_security_event na Task 3) nao define created_at manualmente,
    # violando o NOT NULL em vez de deixar o banco aplicar now().
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
