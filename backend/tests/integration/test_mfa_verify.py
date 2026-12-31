import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.main import app
from app.models.user import User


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


@pytest.mark.asyncio
async def test_mfa_verify_wrong_code_records_security_event(logged_in_with_mfa_secret):
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": "000000",
    })
    assert resp.status_code == 401

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": logged_in_with_mfa_secret["tenant_id"]},
        )
        row = (await session.execute(
            text("SELECT event_type, detail FROM security_events WHERE tenant_id = :t AND event_type = 'auth.mfa_failed'"),
            {"t": logged_in_with_mfa_secret["tenant_id"]},
        )).first()
        assert row is not None
        # SOAR (ver app/core/soar_actions.py): o user_id precisa estar no
        # detail para a regra auth.mfa_failed.burst_per_user conseguir
        # agrupar por usuario e suspender o alvo certo.
        assert row.detail["user_id"] == logged_in_with_mfa_secret["id"]


# Achado de auditoria (ver comentario em app/api/v1/auth.py::mfa_verify):
# is_active nunca era checado aqui, entao uma conta suspensa DEPOIS de ja
# ter um mfa_challenge_token valido (5 min) ainda completava o login com o
# codigo TOTP correto. Aqui ja houve senha certa + segundo fator certo --
# sem enumeracao a proteger, a mensagem pode ser especifica.
@pytest.mark.asyncio
async def test_mfa_verify_rejects_suspended_account_even_with_correct_code(logged_in_with_mfa_secret):
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": logged_in_with_mfa_secret["tenant_id"]},
        )
        user = (await session.execute(
            select(User).where(User.id == logged_in_with_mfa_secret["id"])
        )).scalar_one()
        user.is_active = False
        await session.commit()

    client = TestClient(app)
    secret = logged_in_with_mfa_secret["secret"]
    code = pyotp.TOTP(secret).now()
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": code,
    })
    assert resp.status_code == 403
    assert resp.json()["detail"] == "conta suspensa"
