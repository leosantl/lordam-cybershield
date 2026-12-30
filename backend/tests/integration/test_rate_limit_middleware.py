from fastapi.testclient import TestClient
from app.main import app

def test_exceeding_rate_limit_returns_429(client_tenant_a_token):
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {client_tenant_a_token}"}
    for _ in range(20):
        client.get("/v1/_whoami", headers=headers)
    resp = client.get("/v1/_whoami", headers=headers)
    assert resp.status_code == 429


def test_login_has_a_stricter_rate_limit_than_the_general_default():
    # Achado da auditoria (V-05): o limite geral (20 req/s) e alto demais
    # para proteger /v1/auth/login contra forca bruta de senha -- permitiria
    # ~72000 tentativas/hora antes de qualquer bloqueio. /v1/auth/login
    # recebe um limite dedicado e bem mais apertado, por (IP, e-mail),
    # independente do limite geral.
    client = TestClient(app)
    payload = {"email": "login-bruteforce-alvo@example.com", "password": "errada"}

    statuses = [client.post("/v1/auth/login", json=payload).status_code for _ in range(6)]

    assert 429 in statuses
    # O 429 precisa aparecer bem antes do limite geral de 20 -- senao nao
    # ha protecao nenhuma alem da ja existente.
    assert statuses.index(429) < 20


def test_login_rate_limit_is_per_email_not_only_per_ip():
    # TestClient usa sempre o mesmo IP fake -- se a chave fosse so IP, um
    # e-mail bloqueado deixaria QUALQUER outro login (de outro usuario,
    # mesma maquina/IP) bloqueado tambem, o que nao e o ataque que
    # queremos conter (forca bruta contra UMA conta) e quebraria logins
    # legitimos atras do mesmo NAT/proxy.
    client = TestClient(app)
    blocked_payload = {"email": "login-bruteforce-outro-alvo@example.com", "password": "errada"}
    for _ in range(5):
        client.post("/v1/auth/login", json=blocked_payload)
    assert client.post("/v1/auth/login", json=blocked_payload).status_code == 429

    other_user_payload = {"email": "outro-usuario-legitimo@example.com", "password": "errada"}
    assert client.post("/v1/auth/login", json=other_user_payload).status_code != 429
