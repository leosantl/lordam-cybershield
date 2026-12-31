# Gap-analysis — SOC 2 / ISO 27001

**O que este documento É:** um levantamento técnico, honesto, de quais controles
dos frameworks SOC 2 (Trust Services Criteria) e ISO 27001 (Anexo A) já têm
implementação real e testada no código deste repositório, e quais não têm —
para servir de ponto de partida a um auditor externo credenciado.

**O que este documento NÃO É:** uma certificação, uma auto-avaliação que
substitui um auditor, ou uma promessa de que o sistema "passa" em uma
auditoria real. SOC 2 exige uma auditoria formal (Tipo I ou Tipo II) por uma
firma de contabilidade licenciada (CPA, sob as normas da AICPA). ISO 27001
exige um SGSI (Sistema de Gestão de Segurança da Informação) documentado,
uma Declaração de Aplicabilidade, auditorias internas e uma auditoria de
certificação por um organismo credenciado (ex.: acreditado pela ISO/IEC
17021-1). Nenhuma sessão de código produz isso — só os controles técnicos
que um desses processos depois verifica.

**Metodologia:** cada linha abaixo cita o arquivo real do repositório (código,
migração ou teste) que sustenta a afirmação. Onde não há evidência no código,
o status é "Ausente" ou "Fora do alcance de código" — nunca presumido.

---

## Controles de acesso

| Controle | Status | Evidência |
|---|---|---|
| Autenticação multifator obrigatória | Implementado | `backend/app/api/v1/auth.py` (`/mfa/setup`, `/mfa/verify`) — TOTP via `pyotp`, testado em `tests/integration/test_mfa_verify.py` |
| Controle de acesso baseado em papel (RBAC) | Implementado | `backend/app/core/rbac.py::require_permission`, usado como dependência FastAPI real em `alerts.py`, `siem.py`, `api_keys.py`, `health.py`, `users.py`, `audit.py`, `dashboard.py`, `tenants.py` |
| Princípio do menor privilégio no banco de dados | Implementado | 7 migrações criam roles Postgres dedicadas e mínimas (`lordam_login_lookup`, `lordam_api_key_lookup`, `lordam_retention_lookup`, `lordam_tenant_lookup`), cada uma com GRANT só nas colunas que o caso de uso exige |
| Revisão periódica de acessos (quem tem qual papel, quando revisado) | Ausente | Não há processo documentado nem automação para revisão periódica de permissões — isso é um processo operacional, não uma função do código |
| Provisionamento/desprovisionamento formal de usuários | Parcial | Existe `DELETE`/soft-delete de usuário (`app/models/base.py::SoftDeleteMixin`), mas não há um fluxo formal de offboarding (ex.: revogar sessões ativas, notificar responsáveis) |

## Isolamento multi-tenant

| Controle | Status | Evidência |
|---|---|---|
| Isolamento de dados entre tenants | Implementado e testado | `FORCE ROW LEVEL SECURITY` em 7 tabelas (ver migrações em `backend/alembic/versions/`), com testes reais de isolamento cruzado em `backend/tests/isolation/` (ex.: `test_db_cross_tenant.py`, `test_api_cross_tenant.py`, `test_siem_events_cross_tenant.py`) |
| Isolamento no motor de busca/SIEM | Implementado e testado | Um índice OpenSearch por tenant, verificado contra uma instância OpenSearch real em `tests/isolation/test_opensearch_tenant_isolation.py` |
| Isolamento no cofre de segredos | Implementado e testado | Um path por tenant no HashiCorp Vault (`backend/app/services/vault_client.py::HashiCorpVaultClient`), verificado em `tests/isolation/test_hashicorp_vault_client.py` contra um Vault real |

## Registro e monitoramento (logging)

| Controle | Status | Evidência |
|---|---|---|
| Trilha de auditoria imutável | Implementado | `audit_logs` com cadeia de hash calculada por trigger de banco (não pela aplicação) — ver `backend/app/core/audit.py` e migração `0010_audit_logs.py`; `UPDATE`/`DELETE` bloqueados por trigger |
| Telemetria de eventos de segurança | Implementado | `security_events` (`backend/app/core/security_events.py`), indexado também no OpenSearch |
| Detecção de padrões de ataque (regras de limiar) | Implementado | `backend/app/core/detection_rules.py` — 5 regras (3 por tenant, 2 por entidade), avaliadas pelo job `backend/app/jobs/detection_job.py` |
| Resposta automatizada a incidentes (SOAR) | Implementado (escopo inicial) | Suspensão automática de usuário após burst de falhas de MFA e revogação automática de API key após burst de usos inválidos — `backend/app/core/soar_actions.py`, testado em `tests/integration/test_soar_response.py` |
| Correlação avançada / detecção baseada em ML | Ausente | As regras atuais são limiares fixos (N eventos em M minutos), não correlação entre sinais nem modelos estatísticos/ML |
| Retenção de eventos | Implementado | `backend/app/jobs/retention_job.py` aplica uma política de retenção por tenant (dias configuráveis) sobre `security_events` |
| Retenção formal documentada (política escrita, prazos por tipo de dado, direitos do titular) | Ausente | O código aplica retenção; não existe um documento de política de retenção de dados assinado pela empresa |

## Criptografia

| Controle | Status | Evidência |
|---|---|---|
| Segredos de MFA cifrados | Implementado | Backend padrão: arquivo Fernet local (`FileVaultClient`); opção de produção: HashiCorp Vault real (`HashiCorpVaultClient`) — `backend/app/services/vault_client.py` |
| Senhas de usuário com hash forte | Implementado | `backend/app/core/security.py::hash_password` (bcrypt via passlib) |
| TLS em trânsito para e-mail (SMTP) | Implementado, opcional | `SMTP_USE_TLS` (default `false` para não quebrar MailHog local) — `backend/app/services/email_client.py` |
| TLS em trânsito para a API pública | Depende da infraestrutura | O gateway (`infra/docker-compose.yml`, serviço `gateway`, Traefik) está configurado para TLS (porta 8443, certificados em `infra/gateway/certs`), mas usar certificados reais (não self-signed) é decisão de implantação, não do código |
| TLS entre backend e OpenSearch | **Desabilitado em dev/CI** | `infra/docker-compose.yml`: `plugins.security.ssl.http.enabled: "false"` — documentado como decisão deliberada só para dev/CI; produção precisaria habilitar TLS no transporte HTTP do OpenSearch, o que não foi feito aqui |
| Criptografia em repouso (disco do banco, backups) | Fora do alcance de código | Depende do provedor de infraestrutura (disco criptografado, KMS) — nenhuma configuração de disco é feita por este repositório |

## Continuidade e recuperação de desastre

| Controle | Status | Evidência |
|---|---|---|
| Backup funcional | Implementado e testado de verdade | `infra/scripts/backup.sh` (pg_dump + SHA-256) e `infra/scripts/restore.sh`, drill real reproduzido e documentado em `docs/evidence/backup-restore-drill.md` |
| Backup agendado/automatizado | Ausente | Os scripts existem e funcionam quando executados manualmente; não há um agendador (cron, job) que os execute periodicamente |
| RPO/RTO definidos e testados | Ausente | Não há objetivo de ponto de recuperação nem de tempo de recuperação documentado ou medido |
| Site de recuperação de desastre / alta disponibilidade | Ausente | A stack (`infra/docker-compose.yml`) é de instância única (um `db`, um `opensearch`, um `vault`) — não há réplica, failover nem segundo ambiente |

## Gestão de vulnerabilidades

| Controle | Status | Evidência |
|---|---|---|
| Análise estática de código (SAST) | Implementado, bloqueante | `.semgrep.yml` (regras próprias) + `p/python` + `p/security-audit`, job `sast` no CI, bloqueante desde que `build` passou a depender dele |
| Análise de dependências vulneráveis | Implementado | Job `dependency-scan` no CI (`pip-audit`) |
| Detecção de segredos vazados em commits | Implementado | Job `secret-scan` no CI (gitleaks, `.gitleaks.toml`) |
| Teste de penetração por terceiros | Ausente | Não realizado — exige uma empresa especializada contratada, fora do alcance de uma sessão de código |
| Programa formal de gestão de vulnerabilidades (SLA de correção por severidade, etc.) | Ausente | Existem os scanners acima; não existe um processo documentado de triagem/SLA de correção |

## Resposta a incidentes

| Controle | Status | Evidência |
|---|---|---|
| Automação de resposta a certos incidentes | Implementado (escopo inicial) | Ver SOAR acima |
| Plano de resposta a incidentes documentado (papéis, escalonamento, comunicação) | Ausente | Não existe um runbook/plano de IR escrito |
| Equipe de monitoramento 24/7 | Ausente | Requer contratação de pessoas — fora do alcance de código |

## Gestão de mudanças

| Controle | Status | Evidência |
|---|---|---|
| CI obrigatório antes de merge (testes, lint, segurança) | Implementado | `.github/workflows/ci.yml` — `build` depende de `test`, `isolation`, `dependency-scan`, `secret-scan`, `sast` |
| Branch protection do GitHub configurada (checks obrigatórios na branch principal) | Não verificado nesta sessão | A API retornou 403 ao consultar (`gh api repos/.../branches/main/protection`) — não confirmado se está de fato ativada nas configurações do repositório |
| Revisão de código humana obrigatória antes de merge | Não verificado | Depende de configuração do repositório (regra de "required reviewers"), não do código em si |

## Pessoas, processos e organização (fora do alcance de código)

| Controle | Status |
|---|---|
| Verificação de antecedentes de funcionários | Ausente — decisão de RH |
| Treinamento de segurança da equipe | Ausente — decisão organizacional |
| Processo formal de avaliação de risco (recorrente, documentado) | Ausente — esta própria auditoria foi pontual, não um processo recorrente institucionalizado |
| Segurança física dos data centers | Depende do provedor de nuvem/hospedagem escolhido |
| Gestão de fornecedores/subprocessadores | Ausente — não há inventário nem contratos de fornecedores documentados |

---

## Resumo

Os controles **técnicos** mais comumente verificados em uma auditoria SOC 2
Tipo I ou numa auditoria interna de ISO 27001 — controle de acesso, MFA,
isolamento multi-tenant, trilha de auditoria imutável, detecção e resposta a
incidentes, gestão de vulnerabilidades, backup testado — têm implementação
real e, na maior parte, testes automatizados comprovando-os.

As lacunas que seguem abertas se dividem em dois grupos:

1. **Endurecimento técnico ainda possível** (alta disponibilidade, TLS em
   todos os saltos, agendamento de backup, RPO/RTO) — poderia ser trabalho de
   código/infraestrutura futuro.
2. **Processos e organização** (RH, treinamento, plano de IR escrito,
   avaliação de risco recorrente, gestão de fornecedores, pentest externo,
   e a auditoria de certificação em si) — exigem decisões e investimento da
   empresa, não uma sessão de código.

Nenhuma afirmação acima substitui o julgamento de um auditor credenciado.
