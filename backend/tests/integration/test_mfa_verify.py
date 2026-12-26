import pyotp
from fastapi.testclient import TestClient
from app.main import app


def test_mfa_verify_issues_final_token_with_correct_code(logged_in_with_mfa_secret):
    client = TestClient(app)
    secret = logged_in_with_mfa_secret["secret"]
    code = pyotp.TOTP(secret).now()
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": code,
    })
    assert resp.status_code == 200
    assert resp.json()["access_token"]


def test_mfa_verify_rejects_wrong_code(logged_in_with_mfa_secret):
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": "000000",
    })
    assert resp.status_code == 401


# Testes abaixo cobrem o fix de consistencia 401-vs-500 (flagged na revisao
# da Task 31, aplicado aqui na Task 33 junto com o novo endpoint mfa_verify):
# tanto mfa_setup quanto mfa_verify chamam decode_access_token sem tratamento
# de excecao algum; um mfa_challenge_token expirado/invalido deve devolver
# 401 (como o TenantContextMiddleware da Task 26 ja faz), nao um 500 cru.
def test_mfa_verify_rejects_garbage_challenge_token_with_401():
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": "token-invalido-ou-expirado",
        "totp_code": "000000",
    })
    assert resp.status_code == 401


def test_mfa_setup_rejects_garbage_challenge_token_with_401():
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/setup", json={
        "mfa_challenge_token": "token-invalido-ou-expirado",
    })
    assert resp.status_code == 401
