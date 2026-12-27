# Arquitetura — Fase 1 (Fundação Segura)

Este documento descreve os componentes reais do sistema LORDAM CyberShield
Enterprise ao final da Fase 1, suas relações, e as fronteiras de isolamento
multi-tenant garantidas em cada camada. Todo componente citado aqui existe no
código deste repositório; os caminhos de arquivo são referências diretas, não
exemplos ilustrativos.

## 1. Diagrama textual dos componentes

```
                               Internet / cliente
                                      |
                                      | HTTPS :8443 (TLS)
                                      v
                        +-------------------------+
                        |   Gateway (Traefik v3.1) |
                        |  infra/docker-compose.yml |
                        |   (serviço "gateway")     |
                        |  infra/gateway/traefik.yml |
                        |  certs: infra/gateway/certs/|
                        +-------------------------+
                                      |
                                      | proxy reverso
                                      v
                        +-------------------------+
                        |   Backend (FastAPI)      |
                        |   backend/app/main.py    |
                        |                           |
                        |  Middlewares (ordem de    |
                        |  execução na entrada):    |
                        |   1. RequestIdMiddleware  |
                        |   2. TenantContextMiddleware
                        |   3. RateLimitMiddleware  |
                        |                           |
                        |  Rotas (backend/app/api/v1):
                        |   /v1/auth        (auth.py)
                        |   /v1/tenants     (tenants.py)
                        |   /v1/audit-logs  (audit.py)
                        |   /v1/users       (users.py)
                        |   /v1/health      (health.py)
                        |   /healthz /readyz (main.py)
                        +-------------------------+
                           |         |          |
         (SQL, RLS por     |         |          | (arquivo local
          tenant, via      |         |          |  cifrado com Fernet)
   app.current_tenant_id)  |         |          v
                           v         |   +---------------------+
                +-------------------+|   | Cofre de segredos    |
                |  PostgreSQL 16     ||   | local (vault)        |
                |  infra/docker-     ||   | backend/app/services/|
                |  compose.yml       ||   |   vault_client.py    |
                |  (serviço "db")    ||   | (VaultClient, 1 arquivo
                |  Row-Level         ||   |  .enc por instalação,|
                |  Security ativado  ||   |  segredo por par     |
                |  por tabela:       ||   |  tenant_id + key)    |
                |  backend/alembic/  ||   +---------------------+
                |  versions/         ||
                |  0011_enable_rls.py||
                +-------------------+|
                                      |
                                      v
                        +-------------------------+
                        | Auditoria imutável        |
                        | tabela audit_logs          |
                        | backend/alembic/versions/  |
                        |   0010_audit_logs.py       |
                        | backend/app/core/audit.py  |
                        | (write_audit_event)        |
                        | hash chain por tenant via  |
                        | trigger trg_audit_logs_    |
                        |   hash_chain; UPDATE/DELETE|
                        | bloqueados por trigger e   |
                        | por REVOKE                 |
                        +-------------------------+

  Job assíncrono de heartbeat / verificação de certificados
  (fora do caminho de requisição HTTP, agendado via cron):

  infra/ansible/playbook.yml (tarefa "Agenda verificacao diaria
  de certificados", cron diário às 3h, executa
  `docker exec lordam-backend python -m app.jobs.cert_check_job`)
         |
         v
  backend/app/jobs/cert_check_job.py (run_cert_check_for_all_tenants)
         |
         v
  backend/app/services/cert_service.py (check_certificate_expiry_and_alert)
  backend/app/services/heartbeat_service.py (register_heartbeat,
     is_stale, detect_silence_and_alert)
         |
         v
  escreve eventos em audit_logs via write_audit_event (mesma tabela/
  cadeia de hash por tenant acima), ex.: "certificate.expiry_warning",
  "agent.silence_detected"
```

## 2. Componentes

### 2.1 Gateway

- Serviço `gateway` em `infra/docker-compose.yml`, imagem `traefik:v3.1`.
- Termina TLS na porta `8443` usando o certificado configurado em
  `infra/gateway/traefik.yml` (`tls.certificates`, apontando para
  `infra/gateway/certs/dev.crt` / `dev.key`).
- Atua como proxy reverso na frente do backend; não tem lógica de
  tenant própria — toda decisão de isolamento acontece downstream, no
  backend e no banco.

### 2.2 Backend (FastAPI)

- Entrypoint `backend/app/main.py`. Monta os routers de
  `backend/app/api/v1/`: `auth.py` (`/v1/auth`), `tenants.py`
  (`/v1/tenants`), `audit.py` (`/v1/audit-logs`), `users.py`
  (`/v1/users`) e `health.py` (`/v1/health`), além de `/healthz` e
  `/readyz` definidos diretamente em `main.py`.
- Três middlewares, registrados em `main.py` na ordem comentada ali
  (Starlette executa o último registrado primeiro na entrada):
  `RequestIdMiddleware` (mais externo — gera/propaga o request id e
  loga toda requisição, mesmo as bloqueadas), depois
  `TenantContextMiddleware` (decodifica o JWT e popula
  `request.state.tenant_id`/`user_id`/`role` — ver
  `backend/app/middleware/tenant_context.py`), e por fim
  `RateLimitMiddleware`.
- `backend/app/database.py::get_db` abre uma sessão por requisição e,
  se `request.state.tenant_id` existir, executa
  `SELECT set_config('app.current_tenant_id', :tid, true)` logo no
  início da transação — é esse valor que as políticas de RLS do
  Postgres leem.

### 2.3 PostgreSQL com Row-Level Security

- Serviço `db` em `infra/docker-compose.yml` (`postgres:16-alpine`,
  banco `lordam`).
- `backend/alembic/versions/0011_enable_rls.py` habilita RLS (`ENABLE`
  + `FORCE ROW LEVEL SECURITY`) em todas as tabelas de negócio
  (`organizations`, `users`, `user_roles`, `api_keys`,
  `service_health`, `agent_versions`, `retention_policies`,
  `audit_logs`, `tenants`) com políticas que comparam `tenant_id` (ou
  `id`, no caso de `tenants`) contra
  `current_setting('app.current_tenant_id', true)`.
- A role de aplicação `lordam_app` (usada pela conexão
  `engine_app`/`AsyncSessionLocal` em `backend/app/database.py`) não é
  dona das tabelas nem superusuário, então não consegue desabilitar o
  RLS nem burlar as políticas.

### 2.4 Cofre de segredos local (vault)

- `backend/app/services/vault_client.py::VaultClient`: um único
  arquivo cifrado com Fernet (`cryptography.fernet`) por instalação
  (`vault_storage_path`, configurável via `app/config.py`), contendo
  um dicionário `{tenant_id: {key: value}}`. Não é um serviço externo
  (não há HashiCorp Vault, AWS Secrets Manager etc. na Fase 1) — é um
  arquivo local gerenciado pelo próprio backend.
- `set_secret`/`get_secret` sempre recebem `tenant_id` explicitamente;
  o isolamento entre tenants é feito na estrutura do dicionário
  decifrado em memória, não por RLS (não há banco envolvido aqui).

### 2.5 Auditoria imutável

- Tabela `audit_logs`, criada em
  `backend/alembic/versions/0010_audit_logs.py`.
- Toda escrita passa por `backend/app/core/audit.py::write_audit_event`,
  que nunca define `prev_hash`/`hash` manualmente — essas colunas são
  calculadas por um trigger de banco (`trg_audit_logs_hash_chain`,
  função `audit_logs_hash_chain`) que busca o último `hash` filtrando
  por `tenant_id = NEW.tenant_id`, formando uma cadeia de hash (SHA-256)
  independente por tenant.
- Dois triggers adicionais (`trg_audit_logs_block_update`,
  `trg_audit_logs_block_delete`) rejeitam qualquer `UPDATE`/`DELETE` na
  tabela levantando exceção, e a migração também executa
  `REVOKE UPDATE, DELETE ON audit_logs FROM PUBLIC` — nem mesmo um
  administrador do tenant consegue apagar ou alterar um registro já
  gravado.

### 2.6 Job de heartbeat / verificação de certificados

- Não roda dentro do processo web: é agendado via cron pelo Ansible,
  em `infra/ansible/playbook.yml` (tarefa "Agenda verificacao diaria
  de certificados", diariamente às 3h), que executa
  `docker exec lordam-backend python -m app.jobs.cert_check_job`.
- `backend/app/jobs/cert_check_job.py::run_cert_check_for_all_tenants`
  itera sobre uma lista de certificados por tenant e chama o
  `checker` (tipicamente
  `backend/app/services/cert_service.py::check_certificate_expiry_and_alert`)
  para cada um, passando `tenant_id` explicitamente.
- Heartbeats de agentes (não certificados) são tratados por
  `backend/app/services/heartbeat_service.py`
  (`register_heartbeat`, `is_stale`, `detect_silence_and_alert`),
  também recebido/escopado por `tenant_id` em todas as chamadas.
- Em ambos os casos, quando um alerta é disparado (expiração de
  certificado ou silêncio de agente), o evento é gravado em
  `audit_logs` via `write_audit_event` — entrando na mesma cadeia de
  hash por tenant descrita em 2.5.

## 3. Fronteiras de isolamento por tenant, camada a camada

| Camada | Mecanismo de isolamento | Teste(s) de isolamento |
|---|---|---|
| **API** | `TenantContextMiddleware` (`backend/app/middleware/tenant_context.py`) ignora qualquer tenant enviado pelo cliente (ex.: header `X-Tenant-Id`) e usa só o `tenant_id` do claim assinado do JWT da sessão; esse valor vira `request.state.tenant_id` e é propagado a toda a camada abaixo. | `backend/tests/isolation/test_api_cross_tenant.py`: `test_tenant_a_cannot_list_tenant_b_users` (GET `/v1/users` nunca retorna usuário de outro tenant) e `test_tenant_a_cannot_read_tenant_b_audit_logs` (GET `/v1/audit-logs` nunca retorna linha de outro tenant, mesmo com atividade concorrente nos dois tenants). |
| **Banco (RLS)** | Políticas de Row-Level Security por tabela (`backend/alembic/versions/0011_enable_rls.py`), aplicadas com `FORCE ROW LEVEL SECURITY` contra o valor de sessão `app.current_tenant_id`, setado por `backend/app/database.py::get_db`; a role `lordam_app` não tem privilégio para desabilitar RLS. | `backend/tests/isolation/test_db_cross_tenant.py`: `test_cannot_read_other_tenant_rows_even_with_correct_filter_attempt` (filtrar explicitamente por `tenant_id` do outro tenant na cláusula `WHERE` não retorna linhas, pois o RLS atua independentemente do filtro da query) e `test_app_role_cannot_disable_rls` (`ALTER TABLE ... DISABLE ROW LEVEL SECURITY` falha por permissão negada para a role `lordam_app`). |
| **Cofre (vault)** | `VaultClient` (`backend/app/services/vault_client.py`) indexa segredos por `tenant_id` dentro do arquivo cifrado; `get_secret`/`set_secret` sempre exigem o `tenant_id` do chamador, sem acesso cruzado implícito. | `backend/tests/isolation/test_vault_isolation.py`: `test_vault_isolates_secrets_by_tenant` (segredos gravados para `tenant-a` e `tenant-b` sob a mesma chave lógica — `mfa` — permanecem distintos e recuperáveis apenas pelo respectivo tenant). |
| **Auditoria** | Cadeia de hash (`prev_hash`/`hash`) calculada pelo trigger `trg_audit_logs_hash_chain` (migração `0010_audit_logs.py`), que encadeia cada registro apenas aos registros do **mesmo** `tenant_id`; combinado com RLS em `audit_logs` (camada acima) e com os triggers/REVOKE que impedem `UPDATE`/`DELETE`. | `backend/tests/isolation/test_audit_chain_per_tenant.py`: `test_each_tenant_has_independent_hash_chain` (um tenant sem registros não enxerga nem é influenciado pela cadeia de outro tenant) e `test_interleaved_inserts_never_cross_reference_other_tenant_hash` (com inserções intercaladas entre dois tenants, cada `prev_hash` referencia só o `hash` anterior do mesmo tenant — nunca há cruzamento de hashes entre cadeias). |

Esses quatro arquivos (`test_api_cross_tenant.py`, `test_db_cross_tenant.py`,
`test_vault_isolation.py`, `test_audit_chain_per_tenant.py`), totalizando os
7 testes citados na tabela acima, residem em `backend/tests/isolation/` e são
executados pelo job `isolation` do CI (`.github/workflows/ci.yml`,
`pytest tests/isolation -v`), obrigatório para merge (ver job `needs:` que
inclui `isolation`).

## 4. Referências cruzadas

- Plano da Fase 1: `docs/plans/2026-12-26-fase1-fundacao-segura.md`.
- Instalação/execução local: `docs/SETUP.md`.
