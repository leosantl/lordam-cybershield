# backend/tests/integration/test_manage_cli.py
#
# Comandos de operacao do servidor (app/scripts/manage.py), executados como
# processo separado -- e assim que rodam em producao.
import subprocess
import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

_BACKEND = Path(__file__).resolve().parents[2]


def _manage(*args, stdin=None):
    return subprocess.run(
        [sys.executable, "-m", "app.scripts.manage", *args],
        cwd=_BACKEND, input=stdin, capture_output=True, text=True, timeout=60,
    )


def _login(client, email, password):
    return client.post("/v1/auth/login", json={"email": email, "password": password})


def test_create_tenant_reset_password_reset_mfa_and_reactivate():
    email = f"cli-{uuid.uuid4().hex[:8]}@example.com"
    created = _manage("create-tenant", "--name", "Cli", "--email", email, "--password-stdin",
                      stdin="Primeira123!\n")
    assert created.returncode == 0, created.stderr

    client = TestClient(app)
    first = _login(client, email, "Primeira123!")
    assert first.status_code == 200
    token = first.json()["mfa_challenge_token"]
    assert client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": token}).status_code == 200

    reset = _manage("reset-password", "--email", email, "--password-stdin", stdin="Segunda123!\n")
    assert reset.returncode == 0, reset.stderr
    assert _login(client, email, "Segunda123!").status_code == 200

    assert _manage("reset-mfa", "--email", email).returncode == 0
    assert _login(client, email, "Segunda123!").json()["mfa_setup_required"] is True

    reactivated = _manage("reactivate-user", "--email", email)
    assert reactivated.returncode == 0, reactivated.stderr
    assert "conta reativada" in reactivated.stdout


def test_unknown_email_fails_with_message():
    result = _manage("reactivate-user", "--email", "ninguem@example.com")
    assert result.returncode != 0
    assert "nenhuma conta" in result.stderr
