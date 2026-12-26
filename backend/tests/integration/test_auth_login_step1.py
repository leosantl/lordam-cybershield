# backend/tests/integration/test_auth_login_step1.py
#
# Testes literais do plano (Task 30, linhas 1667-1678), mais um teste
# adicional (claramente marcado abaixo) que nao esta no plano: cobre o
# caso de e-mail inexistente, para confirmar explicitamente que a resposta
# 401 e identica (mesmo status, mesma mensagem) tanto para "e-mail nao
# cadastrado" quanto para "senha errada" -- o ponto central da observacao
# de seguranca da Task 30 (nao vazar quais e-mails existem).
from fastapi.testclient import TestClient
from app.main import app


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
