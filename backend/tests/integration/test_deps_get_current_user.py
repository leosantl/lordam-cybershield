# backend/tests/integration/test_deps_get_current_user.py
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from app.core.deps import get_current_user


def _build_client(tenant_id=None, user_id=None, role=None):
    """Monta uma app FastAPI isolada com uma rota protegida por
    get_current_user, e uma fake middleware que simula exatamente o que
    o TenantContextMiddleware (Task 26) faz: popular request.state antes
    da rota rodar. Isso testa a dependency isoladamente, sem precisar de
    um JWT real nem do fluxo de login."""
    app = FastAPI()

    @app.middleware("http")
    async def fake_tenant_context(request: Request, call_next):
        if tenant_id is not None:
            request.state.tenant_id = tenant_id
        if user_id is not None:
            request.state.user_id = user_id
        if role is not None:
            request.state.role = role
        return await call_next(request)

    @app.get("/v1/_protected")
    async def protected(current_user: dict = Depends(get_current_user)):
        return current_user

    return TestClient(app)


def test_get_current_user_returns_state_when_populated():
    client = _build_client(tenant_id="t1", user_id="u1", role="administrador")
    resp = client.get("/v1/_protected")
    assert resp.status_code == 200
    assert resp.json() == {"tenant_id": "t1", "user_id": "u1", "role": "administrador"}


def test_get_current_user_rejects_when_state_not_populated():
    client = _build_client()
    resp = client.get("/v1/_protected")
    assert resp.status_code == 401


def test_get_current_user_rejects_when_only_tenant_id_set():
    client = _build_client(tenant_id="t1")
    resp = client.get("/v1/_protected")
    assert resp.status_code == 401


def test_get_current_user_rejects_when_only_user_id_set():
    client = _build_client(user_id="u1")
    resp = client.get("/v1/_protected")
    assert resp.status_code == 401
