# backend/app/main.py
from fastapi import FastAPI, Request, Response
from app.logging_config import configure_logging
from app.database import check_db_connection
from app.middleware.tenant_context import TenantContextMiddleware

configure_logging()

app = FastAPI(title="LORDAM CyberShield Enterprise API", version="1.0.0-fase1")

app.add_middleware(TenantContextMiddleware)

@app.get("/v1/_whoami")
async def whoami(request: Request):
    return {"tenant_id": request.state.tenant_id, "user_id": request.state.user_id}

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

@app.get("/readyz")
async def readyz(response: Response):
    try:
        await check_db_connection()
        return {"status": "ok"}
    except Exception:
        response.status_code = 503
        return {"status": "unavailable"}
