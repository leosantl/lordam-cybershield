# backend/app/middleware/rate_limit.py
import time
from collections import defaultdict, deque
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

WINDOW_SECONDS = 1
MAX_REQUESTS = 20

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque] = defaultdict(deque)

    async def dispatch(self, request, call_next):
        key = getattr(request.state, "tenant_id", None) or request.client.host
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= MAX_REQUESTS:
            return JSONResponse({"detail": "rate limit excedido"}, status_code=429)
        bucket.append(now)
        return await call_next(request)
