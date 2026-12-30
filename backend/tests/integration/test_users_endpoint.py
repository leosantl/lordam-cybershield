# backend/tests/integration/test_users_endpoint.py
#
# Teste literal da Task 39 (linhas 2179-2184 do plano): confirma que o
# endpoint POST /v1/users ignora qualquer `tenant_id` enviado pelo cliente
# no corpo da requisicao -- o tenant do novo usuario sempre vem da sessao
# autenticada (request.state.tenant_id / user["tenant_id"]), nunca do
# payload. Isso previne que um cliente malicioso ou com bug grave consiga
# criar um usuario em outro tenant so por enviar um `tenant_id` diferente
# no JSON.
def test_create_user_ignores_client_supplied_tenant_id(client_tenant_a, tenant_a, tenant_b):
    resp = client_tenant_a.post("/v1/users", json={
        "email": "novo@a.com", "password": "Secret123!", "role": "analista", "tenant_id": str(tenant_b.id),
    })
    assert resp.status_code == 201
    assert resp.json()["tenant_id"] == str(tenant_a.id)


# Fix pos-auditoria de seguranca (achado ALTO-2): faltava require_permission
# nesta rota -- qualquer membro autenticado do tenant, inclusive o papel
# "cliente" (permissoes vazias), conseguia enumerar e-mails/IDs de todos os
# usuarios do tenant. Mesma permissao ja exigida por POST /v1/users.
def test_cliente_cannot_list_users(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/users")
    assert resp.status_code == 403


def test_analista_cannot_list_users(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/users")
    assert resp.status_code == 403


def test_administrador_can_list_users(client_tenant_a):
    resp = client_tenant_a.get("/v1/users")
    assert resp.status_code == 200
