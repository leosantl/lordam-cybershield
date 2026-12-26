# backend/app/main.py
from fastapi import FastAPI, Request, Response
from app.logging_config import configure_logging
from app.database import check_db_connection
from app.middleware.tenant_context import TenantContextMiddleware
from app.api.v1.auth import router as auth_router
from app.api.v1.tenants import router as tenants_router
from app.api.v1.audit import router as audit_router
from app.api.v1.users import router as users_router

configure_logging()

app = FastAPI(title="LORDAM CyberShield Enterprise API", version="1.0.0-fase1")

app.add_middleware(TenantContextMiddleware)
app.include_router(auth_router)
app.include_router(tenants_router)
app.include_router(audit_router)
app.include_router(users_router)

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
