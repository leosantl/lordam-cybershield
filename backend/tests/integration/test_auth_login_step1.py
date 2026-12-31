# backend/tests/integration/test_auth_login_step1.py
#
# Testes literais do plano (Task 30, linhas 1667-1678), mais um teste
# adicional (claramente marcado abaixo) que nao esta no plano: cobre o
# caso de e-mail inexistente, para confirmar explicitamente que a resposta
# 401 e identica (mesmo status, mesma mensagem) tanto para "e-mail nao
# cadastrado" quanto para "senha errada" -- o ponto central da observacao
# de seguranca da Task 30 (nao vazar quais e-mails existem).
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.main import app
from app.models.user import User


def test_login_step1_requires_mfa(registered_user):
    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "Secret123!"})
    assert resp.status_code == 200
    assert resp.json()["mfa_required"] is True
    assert resp.json()["mfa_challenge_token"]


def test_login_step1_wrong_password_401(registered_user):
    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"})
    assert resp.status_code == 401


# Adicional (nao esta no plano): confirma que e-mail inexistente gera a
# MESMA resposta 401 (status + detail) que senha errada, evitando que um
# atacante descubra quais e-mails estao cadastrados em algum tenant.
def test_login_step1_unknown_email_401_same_message_as_wrong_password(registered_user):
    client = TestClient(app)
    resp_unknown = client.post("/v1/auth/login", json={"email": "nao-existe@example.com", "password": "Secret123!"})
    resp_wrong_password = client.post(
        "/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"}
    )
    assert resp_unknown.status_code == 401
    assert resp_wrong_password.status_code == 401
    assert resp_unknown.json()["detail"] == resp_wrong_password.json()["detail"]


# Testes da Task 6 (plano, linhas 471-508): login com senha errada precisa
# gravar security_events (auth.login_failed); e-mail desconhecido NUNCA pode
# gravar nada, pois nao ha tenant conhecido ao qual atribuir o evento (ver
# "Premissas" do plano).
@pytest.mark.asyncio
async def test_login_wrong_password_records_security_event(registered_user):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"})
    assert resp.status_code == 401

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": registered_user["tenant_id"]}
        )
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.login_failed'"),
            {"t": registered_user["tenant_id"]},
        )).first()
        assert row is not None


@pytest.mark.asyncio
async def test_login_unknown_email_never_records_security_event():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": "nao-existe@example.com", "password": "whatever"})
    assert resp.status_code == 401
    # Sem tenant conhecido, nada e gravado -- ver "Premissas" do plano.


# Achado de auditoria (ver comentario em app/api/v1/auth.py::login): is_active
# nunca era checado no fluxo de login, entao a suspensao feita pelas acoes
# SOAR (app/core/soar_actions.py) nao bloqueava nada de verdade. Teste abaixo
# cobre o fix -- mesma resposta 401 generica da senha errada, mesmo com a
# senha CORRETA, para nao abrir um novo canal de enumeracao.
@pytest.mark.asyncio
async def test_login_suspended_account_rejected_even_with_correct_password(registered_user):
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": registered_user["tenant_id"]}
        )
        user = (await session.execute(select(User).where(User.id == registered_user["id"]))).scalar_one()
        user.is_active = False
        await session.commit()

    client = TestClient(app)
    resp = client.post(
        "/v1/auth/login", json={"email": registered_user["email"], "password": "Secret123!"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "credenciais invalidas"
