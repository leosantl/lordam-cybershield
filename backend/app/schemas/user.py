# backend/app/schemas/user.py
from pydantic import BaseModel, EmailStr

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: str
    # Propositalmente SEM campo tenant_id: o tenant sempre vem da sessao (request.state.tenant_id).

class UserOut(BaseModel):
    id: str
    email: str
    tenant_id: str
