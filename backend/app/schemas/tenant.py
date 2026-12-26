# backend/app/schemas/tenant.py
from pydantic import BaseModel
import uuid

class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    is_active: bool

    model_config = {"from_attributes": True}

class TenantUpdate(BaseModel):
    name: str | None = None
