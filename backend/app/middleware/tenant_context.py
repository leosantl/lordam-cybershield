# backend/app/middleware/tenant_context.py
import jwt as pyjwt_module  # alias para nao colidir com o modulo `jwt` externo em outros arquivos
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from app.core.security import decode_access_token_allow_expired, decode_session_token
from app.core.security_events import record_security_event_best_effort

EXEMPT_PATHS = {"/healthz", "/readyz", "/docs", "/openapi.json",
                "/v1/auth/login", "/v1/auth/register", "/v1/auth/mfa/verify",
                # Adicionado na Task 31: como /v1/auth/mfa/setup roda no mesmo
                # momento do fluxo (apos a etapa 1 do login, antes do access
                # token final existir), o cliente so tem o mfa_challenge_token
                # -- nao um "Authorization: Bearer" de sessao -- exatamente
                # como ja valia para /v1/auth/mfa/verify acima. O proprio
                # endpoint decodifica e valida esse challenge token
                # (decode_access_token), entao a rota continua protegida;
                # so nao pelo Bearer header que este middleware exige.
                "/v1/auth/mfa/setup",
                # Adicionado na issue #4: agentes de campo (field agents) sao o
                # chamador real pretendido de /v1/health/heartbeat, e nao devem
                # precisar de uma sessao humana logada (JWT) so para enviar um
                # heartbeat -- eles autenticam com uma ApiKey (header
                # "X-API-Key") em vez disso. O proprio endpoint (app/api/v1/
                # health.py::heartbeat) faz sua propria autenticacao dupla:
                # ou X-API-Key (via authenticate_api_key), ou um
                # "Authorization: Bearer" de sessao normal (decodificado do
                # mesmo jeito que este middleware faria, via
                # decode_access_token) -- preservando as chamadas manuais/
                # administrativas existentes via JWT sem nenhuma mudanca de
                # comportamento. Exatamente o mesmo precedente de
                # /v1/auth/mfa/setup acima.
                "/v1/health/heartbeat"}

class TenantContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse({"detail": "not authenticated"}, status_code=401)
        raw_token = auth_header.removeprefix("Bearer ")
        try:
            claims = decode_session_token(raw_token)
        except pyjwt_module.ExpiredSignatureError:
            # Assinatura valida (PyJWT so levanta ExpiredSignatureError
            # DEPOIS de validar a assinatura) -- tenant_id e confiavel.
            try:
                expired_claims = decode_access_token_allow_expired(raw_token)
                await record_security_event_best_effort(
                    tenant_id=expired_claims["tenant_id"], event_type="auth.token_invalid",
                )
            except Exception:
                pass
            return JSONResponse({"detail": "invalid token"}, status_code=401)
        except Exception:
            # Assinatura invalida/token corrompido: nenhum claim e confiavel,
            # entao nao gravamos security_event (ver "Premissas" do plano).
            return JSONResponse({"detail": "invalid token"}, status_code=401)
        # Qualquer "X-Tenant-Id" ou campo de tenant enviado pelo cliente e ignorado:
        # o unico tenant valido e o que vem do claim assinado do JWT da sessao.
        request.state.tenant_id = claims["tenant_id"]
        request.state.user_id = claims["sub"]
        request.state.role = claims.get("role")
        return await call_next(request)
