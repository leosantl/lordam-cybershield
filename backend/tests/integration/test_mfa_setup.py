from fastapi.testclient import TestClient
from app.main import app

def test_mfa_setup_returns_otpauth_url(logged_in_step1):
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": logged_in_step1["mfa_challenge_token"]})
    assert resp.status_code == 200
    assert resp.json()["otpauth_url"].startswith("otpauth://totp/")
