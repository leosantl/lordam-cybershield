# backend/app/schemas/api_key.py
from datetime import datetime

from pydantic import BaseModel


class ApiKeyCreate(BaseModel):
    name: str
    expires_at: datetime | None = None
    # Propositalmente SEM campo tenant_id: o tenant sempre vem da sessao
    # (current_user["tenant_id"]), nunca do corpo da requisicao.


class ApiKeyCreateOut(BaseModel):
    id: str
    name: str
    api_key: str  # chave crua -- aparece SOMENTE nesta resposta, uma unica vez.
    expires_at: datetime | None


class ApiKeyOut(BaseModel):
    id: str
    name: str
    is_active: bool
    expires_at: datetime | None
    created_at: datetime
