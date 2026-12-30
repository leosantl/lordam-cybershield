# backend/app/middleware/rate_limit.py
import json
import time
from collections import defaultdict, deque
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

WINDOW_SECONDS = 1
MAX_REQUESTS = 20

# Fix pos-auditoria de seguranca (achado V-05): o limite geral acima (20
# req/s) e alto demais para proteger especificamente a tentativa de senha
# -- permitiria ~72000 tentativas/hora antes de qualquer bloqueio.
# /v1/auth/login recebe um segundo bucket, bem mais apertado, por (IP,
# e-mail) -- nunca so por IP (bloquearia logins legitimos de outros
# usuarios atras do mesmo NAT/proxy) e nunca por tenant_id (a rota roda
# antes do tenant ser conhecido) -- que se soma ao limite geral acima,
# nunca o substitui.
AUTH_WINDOW_SECONDS = 60
AUTH_MAX_REQUESTS = 5
_RATE_LIMITED_AUTH_PATHS = frozenset({"/v1/auth/login"})

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque] = defaultdict(deque)
        self._auth_hits: dict[str, deque] = defaultdict(deque)

    def _exceeds(self, bucket: deque, *, window_seconds: float, max_requests: int, now: float) -> bool:
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        return len(bucket) >= max_requests

    async def dispatch(self, request, call_next):
        now = time.monotonic()

        if request.url.path in _RATE_LIMITED_AUTH_PATHS:
            # Le o corpo aqui e cacheia (Starlette guarda em request._body);
            # o handler da rota ainda consegue le-lo normalmente depois.
            email = ""
            try:
                email = (json.loads(await request.body()) or {}).get("email", "") or ""
            except Exception:
                pass
            auth_key = f"{request.client.host}:{email.strip().lower()}"
            auth_bucket = self._auth_hits[auth_key]
            if self._exceeds(auth_bucket, window_seconds=AUTH_WINDOW_SECONDS, max_requests=AUTH_MAX_REQUESTS, now=now):
                return JSONResponse({"detail": "rate limit excedido"}, status_code=429)
            auth_bucket.append(now)

        key = getattr(request.state, "tenant_id", None) or request.client.host
        bucket = self._hits[key]
        if self._exceeds(bucket, window_seconds=WINDOW_SECONDS, max_requests=MAX_REQUESTS, now=now):
            return JSONResponse({"detail": "rate limit excedido"}, status_code=429)
        bucket.append(now)
        return await call_next(request)
