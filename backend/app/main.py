# backend/app/main.py
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from app.config import check_production_secrets, get_settings, parse_cors_origins
from app.logging_config import configure_logging
from app.database import check_db_connection
from app.middleware.tenant_context import TenantContextMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import RequestIdMiddleware
from app.api.v1.auth import router as auth_router
from app.api.v1.tenants import router as tenants_router
from app.api.v1.audit import router as audit_router
from app.api.v1.users import router as users_router
from app.api.v1.health import router as health_router
from app.api.v1.api_keys import router as api_keys_router
from app.api.v1.siem import router as siem_router
from app.api.v1.alerts import router as alerts_router
from app.api.v1.dashboard import router as dashboard_router
from app.jobs.scheduler import start_scheduler

configure_logging()
check_production_secrets(get_settings())

_production = get_settings().environment == "production"
app = FastAPI(
    title="LORDAM CyberShield Enterprise API", version="1.0.0-fase1",
    docs_url=None if _production else "/docs",
    redoc_url=None if _production else "/redoc",
    openapi_url=None if _production else "/openapi.json",
)

# Starlette executa os middlewares na ordem INVERSA a de registro (o ultimo
# registrado via add_middleware roda primeiro no caminho de entrada da
# requisicao -- confirmado empiricamente). Por isso RateLimitMiddleware e
# registrado ANTES de TenantContextMiddleware aqui: na pratica isso faz
# TenantContextMiddleware.dispatch rodar primeiro (preenchendo
# request.state.tenant_id) e so depois RateLimitMiddleware.dispatch, que
# e o comportamento pedido pelo plano ("para ja ter request.state.tenant_id
# quando aplicavel" -- Task 41).
app.add_middleware(RateLimitMiddleware)
app.add_middleware(TenantContextMiddleware)
# RequestIdMiddleware e registrado por ultimo de proposito: pela mesma regra
# de ordem usada acima (o ultimo registrado via add_middleware roda primeiro
# no caminho de entrada), isso o torna o middleware MAIS EXTERNO. Assim seu
# dispatch roda antes de TenantContextMiddleware e RateLimitMiddleware na
# entrada (gerando/propagando o request_id cedo) e so termina (seta o header
# X-Request-Id e grava o log de acesso) depois que toda a cadeia interna --
# incluindo rejeicoes de rate limit ou de tenant -- ja retornou. Isso garante
# correlation id e log estruturado para TODAS as requisicoes, mesmo as
# bloqueadas por esses middlewares.
app.add_middleware(RequestIdMiddleware)
# CORSMiddleware registrado por ULTIMO de proposito (mesma regra de ordem
# documentada acima): isso o torna o mais externo de todos, antes ate do
# RequestIdMiddleware. E necessario para que o preflight OPTIONS do
# navegador seja respondido diretamente por ele (sem ser barrado por
# rate limit/tenant context) e para que o header Access-Control-Allow-Origin
# va em TODA resposta, inclusive as que erram dentro dos middlewares
# internos. Achado real (nao hipotetico): sem isso, nenhum navegador
# deixa o frontend chamar esta API de outra origem -- ver config.py,
# cors_allowed_origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(get_settings().cors_allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(tenants_router)
app.include_router(audit_router)
app.include_router(users_router)
app.include_router(health_router)
app.include_router(api_keys_router)
app.include_router(siem_router)
app.include_router(alerts_router)
app.include_router(dashboard_router)

@app.on_event("startup")
async def _on_startup():
    start_scheduler()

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
