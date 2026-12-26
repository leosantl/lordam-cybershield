# backend/app/middleware/request_id.py
import logging
import uuid

from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("lordam.access")

class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-Id", str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        logger.info("request", extra={"request_id": request_id, "path": request.url.path, "status": response.status_code})
        return response
