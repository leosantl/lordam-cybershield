# backend/app/core/security.py
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
import jwt
from app.config import get_settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return _pwd_context.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return _pwd_context.verify(password, password_hash)

def create_access_token(claims: dict, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes or settings.jwt_access_token_minutes)
    payload = {**claims, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])

MFA_CHALLENGE_PURPOSE = "mfa_challenge"

def decode_session_token(token: str) -> dict:
    # O token de desafio MFA prova apenas a senha: nunca pode valer como sessao.
    claims = decode_access_token(token)
    if claims.get("purpose") == MFA_CHALLENGE_PURPOSE:
        raise jwt.InvalidTokenError("token de desafio MFA nao e token de sessao")
    return claims

def decode_challenge_token(token: str) -> dict:
    claims = decode_access_token(token)
    if claims.get("purpose") != MFA_CHALLENGE_PURPOSE:
        raise jwt.InvalidTokenError("token nao e um desafio MFA")
    return claims

def decode_access_token_allow_expired(token: str) -> dict:
    # Usado SOMENTE para extrair claims de um token cuja ASSINATURA e valida
    # mas que falhou por estar expirado -- o PyJWT verifica a assinatura
    # ANTES de checar "exp" (ExpiredSignatureError so e levantado depois da
    # assinatura ja ter sido validada), entao as claims aqui sao confiaveis
    # mesmo com verify_exp=False. Nunca usar para um token com assinatura
    # invalida (essa chamada ainda levanta nesse caso).
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm], options={"verify_exp": False})
