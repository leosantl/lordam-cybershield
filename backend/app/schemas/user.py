# backend/app/schemas/user.py
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    role: Literal["administrador", "analista", "cliente"]
    # Propositalmente SEM campo tenant_id: o tenant sempre vem da sessao (request.state.tenant_id).

class UserOut(BaseModel):
    id: str
    email: str
    tenant_id: str
    is_active: bool
