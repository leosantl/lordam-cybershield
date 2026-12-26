# backend/app/models/organization.py
import uuid
from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin

class Organization(Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "organizations"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
