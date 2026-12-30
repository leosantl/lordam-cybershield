from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.deps import get_current_user
from app.core.rbac import require_permission

# Refatoracao: antes, `require_permission(code)(user)` so podia ser chamado
# manualmente dentro do corpo de cada handler -- padrao que, duas vezes
# seguidas (GET /v1/users e GET /v1/audit-logs), foi simplesmente esquecido
# por quem escreveu o endpoint, abrindo dois achados de auditoria. Agora
# `require_permission(code)` e, ele mesmo, usavel como `Depends(...)` do
# FastAPI (o parametro `current_user` tem `Depends(get_current_user)` como
# default), entao a checagem de permissao vira parte da assinatura da rota
# -- visivel de relance e impossivel de "esquecer de chamar", porque nao ha
# mais nada para chamar dentro do corpo.


def _build_app(code: str) -> FastAPI:
    app = FastAPI()

    @app.get("/protegido")
    async def protegido(user: dict = Depends(require_permission(code))):
        return {"role": user["role"]}

    return app


def test_require_permission_as_depends_allows_role_with_grant():
    app = _build_app("audit.read")
    app.dependency_overrides[get_current_user] = lambda: {
        "tenant_id": "t1", "user_id": "u1", "role": "administrador",
    }
    client = TestClient(app)
    resp = client.get("/protegido")
    assert resp.status_code == 200
    assert resp.json() == {"role": "administrador"}


def test_require_permission_as_depends_denies_role_without_grant():
    app = _build_app("audit.read")
    app.dependency_overrides[get_current_user] = lambda: {
        "tenant_id": "t1", "user_id": "u1", "role": "cliente",
    }
    client = TestClient(app)
    resp = client.get("/protegido")
    assert resp.status_code == 403


def test_require_permission_as_depends_still_requires_authentication():
    # get_current_user (sem override) levanta 401 quando request.state nao
    # tem tenant_id/user_id -- confirma que o encadeamento Depends continua
    # exigindo autenticacao antes mesmo de chegar na checagem de papel.
    app = _build_app("audit.read")
    client = TestClient(app)
    resp = client.get("/protegido")
    assert resp.status_code == 401
