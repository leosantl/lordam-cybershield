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
    login_resp = client.post("/v1/auth/login", json={
        "email": logged_in_with_mfa_secret["email"], "password": "Secret123!",
    })
    assert login_resp.status_code == 200
    second_challenge_token = login_resp.json()["mfa_challenge_token"]

    resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": second_challenge_token})
    assert resp.status_code == 403
