# backend/tests/integration/test_cors_middleware.py
#
# Achado real, verificado num navegador de verdade (Chromium via
# Playwright), nao um teste automatizado: sem CORSMiddleware, o navegador
# bloqueia TODA chamada do frontend (outra origem) para esta API --
# "Response to preflight request doesn't pass access control check" --
# mesmo com credenciais corretas. TestClient (ASGI in-process) exercita o
# mesmo CORSMiddleware que um navegador real veria, entao os headers
# aqui sao os headers que decidem se o navegador deixa ou bloqueia.
from fastapi.testclient import TestClient

from app.main import app

_ALLOWED_ORIGIN = "http://localhost:3000"


def test_preflight_from_allowed_origin_is_approved():
    client = TestClient(app)
    resp = client.options(
        "/v1/auth/login",
        headers={
            "Origin": _ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == _ALLOWED_ORIGIN


def test_actual_response_carries_cors_header_for_allowed_origin():
    client = TestClient(app)
    resp = client.get("/healthz", headers={"Origin": _ALLOWED_ORIGIN})
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == _ALLOWED_ORIGIN


def test_response_has_no_cors_header_for_disallowed_origin():
    # Sem o header Access-Control-Allow-Origin correspondente, um navegador
    # real bloqueia a leitura da resposta pelo JS que fez a chamada -- e
    # exatamente a defesa que queremos manter para qualquer origem que nao
    # esteja na allowlist (CORS_ALLOWED_ORIGINS).
    client = TestClient(app)
    resp = client.get("/healthz", headers={"Origin": "http://nao-autorizado.example.com"})
    assert resp.status_code == 200
    assert "access-control-allow-origin" not in resp.headers
