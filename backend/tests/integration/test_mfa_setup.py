from urllib.parse import parse_qs, urlparse

import pyotp
from fastapi.testclient import TestClient
from app.main import app

def test_mfa_setup_returns_otpauth_url(logged_in_step1):
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": logged_in_step1["mfa_challenge_token"]})
    assert resp.status_code == 200
    assert resp.json()["otpauth_url"].startswith("otpauth://totp/")


# Fix pos-auditoria de seguranca (achado CRITICO): quem so sabe a senha de
# uma conta ja com MFA cadastrado nao pode mais sobrescrever o segredo TOTP
# chamando este endpoint de novo -- o mfa_challenge_token (Task 30) so prova
# posse da senha, nunca do segundo fator ja existente. Sem este bloqueio, um
# atacante com a senha completava o login sozinho: cadastrava um segredo
# proprio aqui e entao chamava /mfa/verify com o proprio codigo, contornando
# o MFA do dono real da conta.
def test_mfa_setup_rejects_second_enrollment_for_same_user(logged_in_with_mfa_secret):
    client = TestClient(app)
    confirm = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": pyotp.TOTP(logged_in_with_mfa_secret["secret"]).now(),
    })
    assert confirm.status_code == 200
    login_resp = client.post("/v1/auth/login", json={
        "email": logged_in_with_mfa_secret["email"], "password": "Secret123!",
    })
    assert login_resp.status_code == 200
    second_challenge_token = login_resp.json()["mfa_challenge_token"]

    resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": second_challenge_token})
    assert resp.status_code == 403


def _secret_from(resp) -> str:
    return parse_qs(urlparse(resp.json()["otpauth_url"]).query)["secret"][0]


# Fechar a tela antes de ler o QR code nao pode travar a conta: enquanto o
# fator nao for confirmado, o login segue pedindo o cadastro e um novo
# segredo substitui o anterior.
def test_unconfirmed_enrollment_can_be_restarted(registered_user):
    client = TestClient(app)
    credentials = {"email": registered_user["email"], "password": "Secret123!"}
    first = client.post("/v1/auth/login", json=credentials).json()
    assert first["mfa_setup_required"] is True
    token = first["mfa_challenge_token"]
    old = _secret_from(client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": token}))
    new = _secret_from(client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": token}))
    assert old != new

    verify = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": token, "totp_code": pyotp.TOTP(new).now(),
    })
    assert verify.status_code == 200
    assert client.post("/v1/auth/login", json=credentials).json()["mfa_setup_required"] is False


# O token de desafio prova so a senha: nao pode valer como sessao.
def test_challenge_token_is_not_accepted_as_session_token(logged_in_step1):
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {logged_in_step1['mfa_challenge_token']}"}
    assert client.get("/v1/_whoami", headers=headers).status_code == 401
    heartbeat = client.post("/v1/health/heartbeat", headers=headers,
                            json={"agent_name": "x", "version": "1"})
    assert heartbeat.status_code == 401
