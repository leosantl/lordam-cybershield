# backend/app/middleware/tenant_context.py
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from app.core.security import decode_access_token

EXEMPT_PATHS = {"/healthz", "/readyz", "/docs", "/openapi.json",
                "/v1/auth/login", "/v1/auth/register", "/v1/auth/mfa/verify"}

class TenantContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse({"detail": "not authenticated"}, status_code=401)
        try:
            claims = decode_access_token(auth_header.removeprefix("Bearer "))
        except Exception:
            return JSONResponse({"detail": "invalid token"}, status_code=401)
        # Qualquer "X-Tenant-Id" ou campo de tenant enviado pelo cliente e ignorado:
        # o unico tenant valido e o que vem do claim assinado do JWT da sessao.
        request.state.tenant_id = claims["tenant_id"]
        request.state.user_id = claims["sub"]
        request.state.role = claims.get("role")
        return await call_next(request)
