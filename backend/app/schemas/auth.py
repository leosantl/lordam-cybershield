# backend/app/schemas/auth.py
from pydantic import BaseModel, EmailStr, Field

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    tenant_name: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class LoginStep1Response(BaseModel):
    mfa_required: bool
    mfa_setup_required: bool
    mfa_challenge_token: str

class MfaVerifyRequest(BaseModel):
    mfa_challenge_token: str
    totp_code: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
