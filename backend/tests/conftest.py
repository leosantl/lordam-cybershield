# backend/tests/conftest.py
#
# Fixtures de dois tenants, compartilhadas por toda a suite (Task 24).
#
# Duas diferencas em relacao ao codigo literal do plano (ambas ja aplicadas
# nas Tasks 22/23, repetidas aqui pelo mesmo motivo):
#
# 1. "SET LOCAL app.current_tenant_id = :t" com bind parameter nao e
#    sintaxe valida no Postgres. Usamos `SELECT set_config(...)`, que e
#    equivalente a SET LOCAL (dura so a transacao atual) mas aceita bind
#    parameters normalmente.
# 2. Com FORCE ROW LEVEL SECURITY em `tenants` (Task 23), inserir uma linha
#    exige que app.current_tenant_id ja seja igual ao id da propria linha
#    ANTES do insert (WITH CHECK). Como `Tenant.id` e um default gerado em
#    Python (uuid4), geramos o uuid no cliente, chamamos `set_config` com
#    esse uuid e so depois construimos/inserimos o Tenant com esse id
#    explicito.
import uuid
from urllib.parse import parse_qs, urlparse

import pyotp
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.security import hash_password
from app.database import AsyncSessionLocal
from app.main import app
from app.models.rbac import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


@pytest_asyncio.fixture
async def tenant_a():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Tenant A", slug=f"tenant-a-{tid}")
        session.add(t)
        await session.commit()
        # Nao chamar session.refresh(t): o SELECT de refresh roda numa nova
        # transacao, em que app.current_tenant_id (SET LOCAL/set_config, valido
        # so na transacao do commit acima) ja nao esta mais configurado -- RLS
        # bloquearia a leitura. Os atributos (id, name, slug, is_active) ja
        # estao disponiveis na instancia apos o flush do commit.
        return t


@pytest_asyncio.fixture
async def tenant_b():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Tenant B", slug=f"tenant-b-{tid}")
        session.add(t)
        await session.commit()
        # Ver comentario equivalente em tenant_a sobre nao chamar refresh().
        return t


@pytest_asyncio.fixture
async def tenant_a_user(tenant_a):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        u = User(tenant_id=tenant_a.id, email="admin@a.com", password_hash=hash_password("Secret123!"))
        session.add(u)
        await session.commit()
        # Ver comentario em tenant_a sobre nao chamar refresh() apos commit.
        return u


@pytest.fixture
def registered_user():
    # Fixture pedida pela Task 30 (linha 1679 do plano): "em
    # backend/tests/conftest.py, chamando o endpoint /v1/auth/register
    # via TestClient" -- adicao local ao conftest compartilhado (base para
    # as tasks seguintes de login/MFA, assim como as fixtures de tenant_a/
    # tenant_b acima vieram da Task 24). Usa um e-mail unico por chamada
    # para nao colidir com outras fixtures/testes que tambem registram
    # usuarios no mesmo banco de teste.
    client = TestClient(app)
    email = f"login-{uuid.uuid4().hex[:10]}@example.com"
    resp = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "Secret123!", "tenant_name": "LoginCo"},
    )
    assert resp.status_code == 201
    body = resp.json()
    return {"id": body["id"], "email": body["email"], "tenant_id": body["tenant_id"]}


@pytest.fixture
def logged_in_step1():
    # Fixture pedida pela Task 31 (linha 1727 do plano): registra um usuario
    # novo e completa a etapa 1 do login (/v1/auth/login) via TestClient,
    # devolvendo o mfa_challenge_token que a Task 31 (mfa/setup) e tasks
    # seguintes (mfa/verify) precisam. Mesmo padrao de `registered_user`
    # (Task 30) -- e-mail unico por chamada para nao colidir com outros
    # testes que rodam contra o mesmo banco.
    client = TestClient(app)
    email = f"mfa-{uuid.uuid4().hex[:10]}@example.com"
    password = "Secret123!"
    register_resp = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "tenant_name": "MfaCo"},
    )
    assert register_resp.status_code == 201
    register_body = register_resp.json()

    login_resp = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    login_body = login_resp.json()

    return {
        "id": register_body["id"],
        "email": email,
        "tenant_id": register_body["tenant_id"],
        "mfa_challenge_token": login_body["mfa_challenge_token"],
    }


@pytest.fixture
def logged_in_with_mfa_secret():
    # Fixture pedida pela Task 33 (linha 1830 do plano): alem de completar a
    # etapa 1 do login (como `logged_in_step1`), chama /v1/auth/mfa/setup
    # para obter um segredo TOTP real -- necessario para os testes de
    # /v1/auth/mfa/verify gerarem um codigo valido com pyotp. Mesmo padrao
    # de e-mail unico por chamada usado em `registered_user`/`logged_in_step1`.
    client = TestClient(app)
    email = f"mfaverify-{uuid.uuid4().hex[:10]}@example.com"
    password = "Secret123!"
    register_resp = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "tenant_name": "MfaVerifyCo"},
    )
    assert register_resp.status_code == 201
    register_body = register_resp.json()

    login_resp = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    mfa_challenge_token = login_resp.json()["mfa_challenge_token"]

    setup_resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": mfa_challenge_token})
    assert setup_resp.status_code == 200
    otpauth_url = setup_resp.json()["otpauth_url"]
    secret = parse_qs(urlparse(otpauth_url).query)["secret"][0]

    return {
        "id": register_body["id"],
        "email": email,
        "tenant_id": register_body["tenant_id"],
        "mfa_challenge_token": mfa_challenge_token,
        "secret": secret,
    }


@pytest_asyncio.fixture
async def tenant_b_user(tenant_b):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_b.id)})
        u = User(tenant_id=tenant_b.id, email="admin@b.com", password_hash=hash_password("Secret123!"))
        session.add(u)
        await session.commit()
        # Ver comentario em tenant_a sobre nao chamar refresh() apos commit.
        return u


async def _build_authenticated_client(tenant, role_name: str, email_prefix: str) -> TestClient:
    # Helper compartilhado (introduzido na Task 36, consolidado na Task 43)
    # por trás de `client_tenant_a`, `client_tenant_a_as_cliente`,
    # `client_tenant_b` e `client_tenant_a_token` abaixo: autentica um
    # usuario com o `role_name` dado DENTRO de um tenant ja existente e
    # devolve um TestClient com o header Authorization ja configurado.
    #
    # Diferente de `registered_user`/`logged_in_step1` (que usam
    # POST /v1/auth/register, sempre criando um tenant NOVO), aqui
    # precisamos autenticar um usuario DENTRO de um tenant ja existente
    # (passado pelo chamador, ex.: a fixture `tenant_a`) -- por isso o
    # usuario e o seu papel (UserRole) sao inseridos diretamente via
    # SQLAlchemy, igual ao padrao ja usado por `tenant_a_user`/`tenant_b_user`.
    # A partir dai o fluxo de login e identico ao das outras fixtures
    # (step1 -> mfa/setup -> mfa/verify) para obter um access_token final
    # com o papel certo.
    password = "Secret123!"
    email = f"{email_prefix}-{uuid.uuid4().hex[:10]}@example.com"
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant.id)})
        role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
        user = User(tenant_id=tenant.id, email=email, password_hash=hash_password(password))
        session.add(user)
        await session.flush()
        session.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=role.id))
        await session.commit()

    client = TestClient(app)
    login_resp = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    mfa_challenge_token = login_resp.json()["mfa_challenge_token"]

    setup_resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": mfa_challenge_token})
    assert setup_resp.status_code == 200
    otpauth_url = setup_resp.json()["otpauth_url"]
    secret = parse_qs(urlparse(otpauth_url).query)["secret"][0]

    verify_resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": mfa_challenge_token,
        "totp_code": pyotp.TOTP(secret).now(),
    })
    assert verify_resp.status_code == 200
    access_token = verify_resp.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {access_token}"})
    return client


@pytest_asyncio.fixture
async def client_tenant_a(tenant_a):
    # TestClient autenticado como administrador de `tenant_a`, com o header
    # Authorization ja configurado (via `_build_authenticated_client`).
    return await _build_authenticated_client(tenant_a, "administrador", "admin-a")


@pytest_asyncio.fixture
async def client_tenant_a_as_cliente(tenant_a):
    # Igual a `client_tenant_a`, mas autenticado com o papel "cliente" em vez
    # de "administrador" -- usado pelos testes que verificam que esse papel
    # nao tem acesso a operacoes restritas a administradores.
    return await _build_authenticated_client(tenant_a, "cliente", "cliente-a")


@pytest_asyncio.fixture
async def client_tenant_a_as_analista(tenant_a):
    # Igual a `client_tenant_a_as_cliente`, mas autenticado com o papel
    # "analista" -- usado pelos testes que verificam acesso a operacoes
    # restritas a analista/administrador (ex.: GET /v1/health/status, Task 58).
    return await _build_authenticated_client(tenant_a, "analista", "analista-a")


@pytest_asyncio.fixture
async def client_tenant_b(tenant_b):
    # Mesmo padrao de `client_tenant_a` acima, mas autenticado dentro de
    # `tenant_b` -- usado pelos testes de isolamento multi-tenant que
    # precisam de dois clientes autenticados em tenants diferentes.
    return await _build_authenticated_client(tenant_b, "administrador", "admin-b")


@pytest_asyncio.fixture
async def client_tenant_a_token(tenant_a):
    # Ao contrario de `client_tenant_a` acima, que devolve um TestClient ja
    # configurado com o header Authorization, aqui o teste quer apenas a
    # string do access_token (ex.: para montar o header manualmente em
    # requests feitos fora do TestClient default). Reaproveita o helper
    # `_build_authenticated_client` por completo, extraindo o token do
    # header Authorization do client resultante em vez de duplicar o fluxo
    # register/login/mfa.
    client = await _build_authenticated_client(tenant_a, "administrador", "token-a")
    return client.headers["Authorization"].removeprefix("Bearer ")
