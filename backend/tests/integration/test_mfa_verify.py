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
