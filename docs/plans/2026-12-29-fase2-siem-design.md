# Design — Fase 2: SIEM-lite (busca e visualização de eventos de segurança)

**Data:** 2026-12-29
**Status:** Design aprovado pelo usuário, pronto para quebra em tarefas (`/turbocharge:plan`).

## Contexto

A Fase 1 ("Fundação segura") está homologada e fechada. "Fase 2" era, até aqui, apenas um nome
genérico usado na Fase 1 para "tudo que vem depois" (SIEM, EDR, NDR, SOAR, IA, Active Defense,
Cloud Security, Compliance Center, Portal do Cliente, modelo comercial) — sem escopo detalhado.

O usuário decidiu, nesta sessão de brainstorm, que a **próxima fase real e isolada** a planejar é
um **SIEM-lite**: busca e visualização de eventos de segurança por tenant. As demais capacidades
(EDR/NDR/SOAR/IA/Active Defense/Cloud Security/Compliance Center/Portal/modelo comercial)
continuam fora de escopo até serem explicitamente priorizadas em fases futuras.

## Escopo desta fase (decidido via perguntas diretas ao usuário)

- **Fontes de evento**: logs de auditoria internos já existentes (`audit_logs`, Fase 1) +
  uma nova fonte de telemetria de autenticação falha (ver abaixo). Agentes de campo externos e
  ingestão de logs de terceiros (syslog, CloudTrail, firewalls) ficam fora desta fase.
- **Capacidade**: busca/visualização de eventos por tenant. **Sem regras de detecção/alerta
  ainda** — correlação e alerta ficam para uma fase futura, depois que a base de busca existir.
- **Acesso**: papéis `administrador` e `analista` (mesmo padrão já usado para `audit.read`/
  `health.read` na Fase 1) — reaproveitando a permissão `audit.read` já existente, não criando
  uma nova permissão.

## Achado importante (motivou expandir o escopo original)

A `audit_logs` de hoje só registra **ações administrativas bem-sucedidas** (criar usuário,
revogar API key, etc.) — login falho, código MFA inválido e uso de API key inválida/expirada/
revogada **não geram nenhum registro hoje**. Um SIEM baseado só nisso não consegue detectar as
coisas mais básicas que um SIEM existe para detectar (força bruta, credencial roubada). Por isso
esta fase inclui uma nova fonte de telemetria dedicada a isso.

## Arquitetura

### Armazenamento: Postgres (fonte da verdade) + OpenSearch (camada de busca)

Decisão explícita do usuário, com o custo operacional apresentado e confirmado antes de seguir:
adotar OpenSearch agora (não Postgres puro), mesmo sabendo que isso significa:
- Um serviço novo no `docker-compose.yml` (mais um processo para manter no ar, monitorar,
  dar backup/restore).
- Nenhum RLS nativo no OpenSearch — isolamento multi-tenant precisa ser construído e testado
  com o mesmo rigor dos testes de isolamento da Fase 1 (ver "Testes" abaixo).
- Scan de vulnerabilidade/patch do OpenSearch também entrando no CI.

Padrão único para as duas fontes de evento (`audit_logs` e a nova `security_events`): o Postgres
recebe o write síncrono (continua sendo o sistema de registro, já coberto pelo backup/restore da
Fase 1); o OpenSearch recebe um write **assíncrono best-effort** logo em seguida — não bloqueia a
resposta HTTP, e se o OpenSearch estiver fora do ar, a operação principal (login, criação de
usuário, etc.) continua funcionando normalmente; só a busca fica temporariamente desatualizada.
Nenhum dado é perdido, porque o Postgres já tem tudo. Sem fila de retry nesta fase (YAGNI — ver
abaixo).

### Isolamento multi-tenant no OpenSearch: um índice por tenant

`siem-{tenant_id}`, não um índice compartilhado com filtro de aplicação. Espelha a filosofia
"deny-by-default" já usada no Postgres com RLS: uma query que não nomeia o índice certo
simplesmente não retorna nada, em vez de depender de um `WHERE` que alguém pode esquecer de
aplicar. Custo aceito: com muitos tenants, o número de índices cresce — aceitável no volume desta
fase; revisitável depois (ex.: rollover por tempo) se o número de tenants crescer muito.

Documentos de `audit_logs` e `security_events` são indexados juntos no mesmo índice do tenant,
com um campo `source` (`"audit"` | `"security"`) para diferenciar — permite busca unificada numa
query só.

## Componentes

1. **Nova tabela Postgres `security_events`** (migration + model, mesmo padrão das demais
   tabelas da Fase 1): `tenant_id`, `event_type` (`auth.login_failed`, `auth.mfa_failed`,
   `auth.api_key_invalid`, `auth.token_invalid`), `detail` (JSON — **nunca** contém senha, código
   MFA, token JWT ou chave de API em texto puro), `ip_address`, `created_at`. Sem hash-chain —
   não é trilha administrativa imutável como `audit_logs`, é telemetria de segurança de maior
   volume.

2. **Pontos de captura** (novo `write_security_event(...)`, mesmo espírito do `write_audit_event`
   já existente):
   - `backend/app/api/v1/auth.py`: login falho (senha incorreta), código MFA inválido.
   - `backend/app/middleware/tenant_context.py`: JWT inválido/expirado.
   - `backend/app/services/api_key_service.py` / `backend/app/api/v1/health.py`: API key
     inválida/expirada/revogada (ponto já identificado na issue #4).

3. **Novo serviço `opensearch_client.py`**: wrapper fino do cliente OpenSearch +
   `index_event_async(tenant_id, source, event)`, disparado como tarefa assíncrona fire-and-forget
   logo após o commit no Postgres.

4. **Novo serviço no `infra/docker-compose.yml`**: OpenSearch, com credencial/URL via variável de
   ambiente (mesmo padrão de segredo via env do resto do projeto — nunca hardcoded, lição direta
   da issue #1).

5. **Nova rota `GET /v1/siem/events`**: filtros (intervalo de datas, tipo de evento, texto livre,
   paginação). Protegida por `require_permission("audit.read")`. Tenant sempre resolvido da
   sessão autenticada — nunca de parâmetro da requisição (regra não-negociável herdada da Fase 1).

6. **Nova página `/siem`** no frontend (Next.js 16), seguindo a identidade visual institucional
   já estabelecida (DIRETRIZ MESTRA): busca + filtro + tabela, sem gráficos/dashboards nesta fase.

7. **Job de retenção** (novo — fecha um gap real encontrado durante este design: a tabela
   `retention_policies` da Fase 1 existe só como model, sem nenhum mecanismo que de fato apague
   dados vencidos; sem corrigir isso agora, `security_events` cresceria sem limite, repetindo o
   padrão de "tabela órfã" já visto com `ApiKey` antes da issue #4). Lê `retention_policies` e
   apaga linhas de `security_events` mais velhas que a janela configurada, tanto no Postgres
   quanto via política de ciclo de vida (ISM) espelhada no OpenSearch.

## Fluxo de dados — exemplos concretos

**Login falho:** `POST /v1/auth/login` com senha errada → tenant identificado via
`lordam_login_lookup` (Task 30, já existente) → 401 genérico ao cliente (sem mudança de
comportamento) → antes de responder, `write_security_event(tenant_id, "auth.login_failed",
ip=..., detail={...})` → commit no Postgres → `index_event_async(...)` disparado sem bloquear a
resposta → documento aparece em `siem-{tenant_id}` no OpenSearch em segundos.

**Busca no SIEM:** analista autenticado chama `GET /v1/siem/events?from=...&to=...&q=login_failed`
→ `require_permission("audit.read")` → tenant só da sessão → query no índice `siem-{tenant_id}`
(nunca parametrizável por índice de outro tenant) → eventos paginados, `audit_logs` e
`security_events` unificados pelo campo `source`.

## Tratamento de erro

- OpenSearch indisponível → login/criação de usuário/etc. continuam funcionando normalmente
  (write ali é best-effort); busca no SIEM fica desatualizada até o OpenSearch voltar, sem perda
  de dado (Postgres já tem tudo).
- Busca no SIEM com OpenSearch fora do ar → `503` claro em `/v1/siem/events` — nunca finge que
  funcionou nem mostra lista vazia como se não houvesse eventos.
- Falha ao gravar em `security_events` no Postgres → não derruba a operação principal; loga erro,
  resposta ao cliente segue normal. Perder um evento de telemetria é aceitável; perder
  disponibilidade de login não é.

## Testes

- **Isolamento**: eventos de tenant A e B são escritos; busca do SIEM de A nunca retorna nada de
  B, no nível do índice OpenSearch (não só por filtro de aplicação) — mesmo rigor dos testes de
  isolamento da Fase 1 (`backend/tests/isolation/`), bloqueante no CI.
- **Captura real**: login falho, MFA inválido e API key inválida realmente geram linha em
  `security_events` (não só o 401/401 de hoje, que não persiste nada).
- **Nunca vaza segredo**: senha/token/chave nunca aparecem em `detail`, nem no Postgres nem no
  payload indexado — mesmo padrão do teste já existente para `ApiKey`
  (`test_api_key_model_has_no_plaintext_key_column`).
- **Resiliência**: OpenSearch fora do ar (mock do cliente lançando erro) não derruba login/criação
  de usuário — operação principal continua retornando 2xx.
- **RBAC**: papel sem `audit.read` recebe 403 em `GET /v1/siem/events`.
- **Retenção**: o job realmente apaga linhas vencidas de `security_events` conforme
  `retention_policies`, no Postgres e no OpenSearch.
- **CI**: OpenSearch adicionado como serviço em `.github/workflows/ci.yml` (mesmo padrão do
  Postgres hoje) — testes acima rodam contra uma instância real, não mockada.

## YAGNI — fora de escopo nesta fase, de propósito

- **Regras de detecção/alerta** — só busca/visualização por enquanto; correlação fica para depois.
- **Fila de retry para falha de indexação no OpenSearch** — best-effort simples basta agora; uma
  fila (Redis/Kafka) seria infraestrutura nova demais para o problema que resolve nesta fase.
- **Rollover de índice por tempo/tenant** — só vira necessário se o número de tenants crescer
  muito; não é problema real ainda.
- **Dashboards/gráficos/agregações no SIEM** — só busca + filtro + tabela; visualização analítica
  fica para quando houver necessidade comprovada.
- **Auditar quem buscou o quê no SIEM** — feature de compliance que pode vir depois, não bloqueia
  o valor desta fase.
- **Agentes de campo, ingestão de log externo (syslog/CloudTrail/firewall de terceiros), EDR,
  NDR, SOAR, IA, Active Defense, Cloud Security, Compliance Center, Portal do Cliente, modelo
  comercial** — seguem fora de escopo, como na Fase 1.

## Próximo passo

Quebra em tarefas via `/turbocharge:plan`, no mesmo padrão de execução TDD + revisão usado na
Fase 1 (Reviewed mode para os pontos sensíveis: isolamento multi-tenant no OpenSearch, captura de
telemetria de autenticação, retenção de dados).
