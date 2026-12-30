# Fase 3 — Detecção/Alertas sobre o SIEM (design)

Data: 2026-12-29
Status: aprovado pelo usuário via `/turbocharge:brainstorm`, pronto para `/turbocharge:plan`.

## Contexto

A Fase 1 (fundação segura) e a Fase 2 (SIEM-lite) já estão homologadas e mescladas em
`main`. A Fase 2 entregou a captura de telemetria de autenticação falha
(`security_events`: `auth.login_failed`, `auth.mfa_failed`, `auth.token_invalid`,
`auth.api_key_invalid`), um índice OpenSearch por tenant para busca, a rota
`GET /v1/siem/events` e a página `/siem`. Até aqui, o sistema só permite que um
humano **procure** eventos manualmente — não existe nenhuma forma de a plataforma
"avisar" que algo suspeito está acontecendo.

A Fase 3 fecha essa lacuna com um motor de **detecção por limiar (threshold)**: um
pequeno conjunto de regras fixas, avaliadas periodicamente contra os
`security_events` já coletados, que geram **alertas** visíveis na plataforma.

## 1. Visão geral e arquitetura

Um job periódico (APScheduler, mesmo padrão do job de retenção da Fase 2) roda a cada
minuto, consulta o Postgres (fonte da verdade, nunca o OpenSearch — mesmo princípio já
estabelecido na Fase 2: o índice de busca é best-effort e pode estar desatualizado ou
fora do ar) e avalia um conjunto fixo de regras de limiar no código. Quando uma regra é
ultrapassada, o sistema cria um registro de **alerta** numa nova tabela `alerts`, com
isolamento multi-tenant via `FORCE ROW LEVEL SECURITY` deny-by-default (mesmo padrão de
toda tabela nova desde a Fase 1).

Cada alerta tem um ciclo de vida simples: nasce com status `aberto`, e administrador ou
analista pode marcá-lo como `reconhecido` ou `resolvido` via `PATCH /v1/alerts/{id}`,
protegida por uma permissão nova `alerts.manage`, concedida a ambos os papéis — mesmo
padrão de `health.write`, hoje compartilhado entre administrador e analista.

Enquanto o limiar continuar ultrapassado (ataque em andamento), o job **não cria um
novo alerta a cada execução**: verifica se já existe um alerta aberto/reconhecido para
aquela mesma regra+tenant e, se sim, só atualiza `last_seen`/`event_count`. Um novo
alerta só nasce depois que o anterior for resolvido.

O frontend ganha uma página nova `/alertas` (lista + status + ação de
reconhecer/resolver), seguindo o mesmo estilo visual institucional de `/siem`, com link
de navegação próprio restrito a administrador/analista.

## 2. Componentes

### Tabela `alerts` (Postgres, nova migração)

| coluna | tipo | notas |
|---|---|---|
| `id` | UUID PK | |
| `tenant_id` | UUID, FK `tenants.id` ON DELETE CASCADE | |
| `rule_name` | string | ex.: `"auth.login_failed.burst"` |
| `status` | string | `aberto` \| `reconhecido` \| `resolvido` |
| `event_count` | integer | quantos eventos alimentaram o alerta na última atualização |
| `window_minutes` | integer | janela da regra no momento da criação |
| `first_seen` | timestamptz | quando o alerta foi criado |
| `last_seen` | timestamptz | última vez que a regra foi reavaliada como ainda ultrapassada |
| `created_at` | timestamptz | `server_default=now()` |
| `resolved_at` | timestamptz, nullable | |
| `resolved_by` | UUID, FK `users.id`, nullable | |

`ENABLE`/`FORCE ROW LEVEL SECURITY`, política `tenant_isolation_alerts` idêntica ao
padrão de `security_events` (Fase 2) e das tabelas da Fase 1 (`USING`/`WITH CHECK`
ambos `tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid`).
`GRANT SELECT, INSERT, UPDATE` para a role de aplicação (sem `DELETE` — alertas não são
apagados nesta fase, só resolvidos).

### Regras fixas (`app/core/detection_rules.py`)

Lista hardcoded de regras, cada uma com `event_type`, `threshold`, `window_minutes` e
um `rule_name`. Primeira leva:

| regra | limiar | janela | descrição |
|---|---|---|---|
| `auth.login_failed.burst` | ≥ 5 | 10 min | possível força bruta de login |
| `auth.mfa_failed.burst` | ≥ 5 | 10 min | possível tentativa de burlar MFA |
| `auth.api_key_invalid.burst` | ≥ 5 | 10 min | possível varredura de chave de API |

`auth.token_invalid` fica fora da v1 — é naturalmente ruidoso (tokens expiram o tempo
todo em uso normal), gerando falsos positivos sem sinal real de ataque.

Cada regra conta eventos **agregados pelo tenant inteiro** (não por e-mail/IP
específico): `COUNT(*) FROM security_events WHERE tenant_id=:t AND event_type=:e AND
created_at > now() - window_minutes`. Mais simples de implementar e testar nesta
primeira versão; granularidade por alvo específico fica para uma fase futura, se houver
demanda real.

### Job de avaliação (`app/jobs/detection_job.py`)

Reaproveita o `AsyncIOScheduler` já criado na Fase 2 (mesmo scheduler, novo job
registrado, mesmo cuidado de idempotência ao registrar/iniciar). Roda a cada minuto,
itera tenants ativos (mesma forma de descobrir tenants que `run_retention_for_all_tenants`
já usa) × regras fixas, conta eventos, e decide criar ou atualizar um alerta conforme a
lógica de deduplicação acima.

### API

- `GET /v1/alerts` — protegida por `audit.read`, tenant sempre da sessão autenticada
  (nunca de query param/body), lista os alertas do tenant.
- `PATCH /v1/alerts/{id}` — protegida por `alerts.manage` (nova permissão, concedida a
  `administrador` e `analista`), atualiza `status` (+ `resolved_at`/`resolved_by` quando
  o novo status é `resolvido`). Um `id` que pertence a outro tenant retorna `404`, nunca
  `403` — mesmo padrão já usado para não revelar a existência de um recurso de outro
  tenant.

### Frontend

- Rota proxy `frontend/app/api/alerts/route.ts` (mesmo padrão de sessão httpOnly →
  bearer da rota de SIEM).
- Página `/alertas`: lista de alertas (regra, status, contagem, primeira/última
  ocorrência) com ação de reconhecer/resolver, mesmos tokens de design (`ink`,
  `surface`, `accent`, `danger`) e convenções já usadas em `/siem`.
- Link de navegação `/alertas` no layout do dashboard, visível só para
  administrador/analista — mesmo padrão de visibilidade do link do SIEM.

## 3. Fluxo de dados

```
Job periódico (a cada 1 min)
  │
  ├─ Para cada tenant ativo:
  │     │
  │     ├─ Para cada regra fixa (ex.: auth.login_failed ≥5/10min):
  │     │     │
  │     │     ├─ COUNT(*) em security_events
  │     │     │   WHERE tenant_id=:t AND event_type=:e
  │     │     │   AND created_at > now() - window_minutes
  │     │     │
  │     │     ├─ count < threshold?  → nada acontece
  │     │     │
  │     │     └─ count >= threshold?
  │     │           │
  │     │           ├─ Já existe alerta aberto/reconhecido
  │     │           │  para essa regra+tenant?
  │     │           │     ├─ Sim → UPDATE last_seen, event_count
  │     │           │     └─ Não → INSERT novo alerta (status=aberto)
  │     │           │
  │     │           └─ (sem escrita no OpenSearch — alertas vivem só
  │     │              no Postgres nesta v1)
  │
GET /v1/alerts (audit.read)
  → tenant da sessão → SELECT alerts WHERE tenant_id=:t
  → frontend /alertas renderiza lista + status

PATCH /v1/alerts/{id} (alerts.manage)
  → valida alerta pertence ao tenant da sessão (RLS garante isso
    mesmo se a rota tivesse um bug)
  → atualiza status (reconhecido/resolvido) + resolved_by/resolved_at
```

## 4. Tratamento de erros e resiliência

- O job de detecção nunca pode derrubar o scheduler nem afetar login/auditoria: cada
  execução é envolvida em try/except por tenant — se a avaliação de um tenant falhar,
  loga o erro e segue para o próximo, em vez de abortar a rodada inteira. Mesma
  filosofia best-effort do job de retenção da Fase 2.
- Falha ao criar/atualizar um alerta é logada e a rodada segue — o próximo ciclo (1 min
  depois) tenta de novo com a contagem atualizada, então não há perda permanente de
  detecção, só atraso de até ~1 minuto.
- `GET /v1/alerts` e `PATCH /v1/alerts/{id}` dependem só do Postgres, não do OpenSearch
  — não herdam o cenário de "503 se o backend de busca cair" da Fase 2.
- Deduplicação de alertas ("um por onda") não tem condição de corrida: o job roda uma
  execução por vez (mesmo padrão do scheduler atual), nunca em paralelo consigo mesmo —
  verificado por teste de isolamento explícito.
- `PATCH /v1/alerts/{id}` em alerta de outro tenant retorna `404`, não `403` — mesmo
  padrão já estabelecido na Fase 1.

## 5. Testes

- Unit: cada regra fixa (limiar certo/errado, janela certa/errada).
- Integration: job cria alerta quando o limiar é ultrapassado; não cria quando está
  abaixo; não duplica alerta enquanto o anterior segue aberto/reconhecido; cria um novo
  alerta depois que o anterior foi resolvido.
- Integration: `GET /v1/alerts` respeita `audit.read`; `PATCH` respeita
  `alerts.manage`; tenant sempre da sessão (nunca de query param/body); `PATCH` em
  alerta de outro tenant retorna 404.
- Isolamento (multi-tenant, bloqueante): tenant A nunca vê nem consegue dar `PATCH` em
  alerta de tenant B; RLS deny-by-default na tabela `alerts` testado com o mesmo padrão
  de "SELECT sem filtro de aplicação retorna vazio" das fases anteriores.
- Frontend: página `/alertas` — lista, troca de status, estados de erro/vazio.

## YAGNI — fora de escopo nesta Fase 3

- Notificações externas (e-mail/Slack/webhook) quando um alerta é criado.
- Regras configuráveis por tenant (limiar/janela ajustáveis pelo cliente).
- Correlação entre tipos de evento diferentes (ex.: login falho + MFA falho do mesmo
  usuário).
- Granularidade por alvo específico (mesmo e-mail/IP), em vez de por tenant inteiro.
- Qualquer item de EDR/NDR/SOAR/IA/Active Defense/Cloud Security/Compliance
  Center/Portal do Cliente/modelo comercial — fora de escopo desde a Fase 1.
- `auth.token_invalid` como gatilho de regra (muito ruidoso em uso normal).

## Checklist final de rastreabilidade (Task 22, Milestone M11)

Conferido após a conclusão das Tasks 1-21 de
`docs/plans/2026-12-29-fase3-deteccao-implementacao.md`, item a item contra este design. Commits
abaixo identificados por hash curto, na branch `feat/fase3-deteccao-m1-m10`.

### Componentes → Task(s) que implementaram

1. **Tabela `alerts`** (migration + model, `FORCE ROW LEVEL SECURITY`, índice composto
   `(tenant_id, rule_name, status)`) → Task 1 (`0cbede3`, "feat: tabela alerts com RLS FORCE
   deny-by-default").
2. **Regras fixas** (`app/core/detection_rules.py`, as 3 regras de limiar, `auth.token_invalid`
   deliberadamente fora) → Task 4 (`eff5731`, "feat: regras fixas de deteccao por limiar").
3. **Job de avaliação** (`app/jobs/detection_job.py`):
   - Criação de alerta ao ultrapassar o limiar → Task 5 (`cb59aec`).
   - Deduplicação (não duplica enquanto aberto/reconhecido) → Task 6 (`b67131c`).
   - Novo alerta depois que o anterior é resolvido → Task 7 (`e4e94d7`).
   - Avalia as 3 regras fixas de uma vez por tenant (`run_detection_for_tenant`) → Task 8
     (`b6896fe`).
   - Descoberta real de tenants ativos + resiliência por tenant (`run_detection_for_all_tenants`)
     → Task 9 (`d220d39`).
   - Agendamento no `AsyncIOScheduler` existente, a cada 1 minuto → Task 10 (`e6e655c`), com um
     fix de flakiness nos testes do scheduler logo em seguida (`d3bd5e6`, não é uma Task do plano,
     é correção de um teste instável introduzido pela própria Task 10).
4. **Role Postgres dedicada `lordam_tenant_lookup`** (infraestrutura nova que viabiliza a
   descoberta de tenants ativos pelo job, ver seção "Premissa" abaixo) → Task 2 (`f7e7be8`, role +
   migração) e Task 3 (`941a2e6`, `list_active_tenant_ids()`).
5. **API**:
   - Permissão nova `alerts.manage` (administrador + analista) → Task 11 (`8e07ea0`).
   - Schemas `AlertOut`/`AlertsResponse`/`AlertUpdate` (ciclo de vida restrito via `Literal`) →
     Task 12 (`636759c`).
   - `GET /v1/alerts` protegida por `audit.read`, tenant sempre da sessão → Task 13 (`303d15d`).
   - `PATCH /v1/alerts/{id}` protegida por `alerts.manage`, 404 (nunca 403) cross-tenant → Task 14
     (`ece8eae`).
6. **Frontend**:
   - Rota proxy `GET /api/alerts` → Task 18 (`345192e`).
   - Rota proxy `PATCH /api/alerts/[id]` → Task 19 (`9e65db1`).
   - Página `/alertas` (lista, reconhecer/resolver, mesmos tokens de design do `/siem`) → Task 20
     (`8a4c916`).
   - Link de navegação `/alertas`, restrito a administrador/analista → Task 21 (`e991127`).

### Fluxo de dados → Task(s) que implementaram cada etapa

- **Job periódico, por tenant ativo × regra fixa, `COUNT(*)` em `security_events`, decide
  INSERT/UPDATE/nada** → a cadeia completa do diagrama do design corresponde, nesta ordem, a Task
  3 (descoberta de tenants), Task 4 (regras), Task 5 (conta e cria), Task 6 (atualiza em vez de
  duplicar), Task 7 (novo ciclo após resolução), Task 8 (as 3 regras por tenant) e Task 9
  (iteração por todos os tenants ativos + resiliência), agendado pela Task 10. Nenhuma escrita no
  OpenSearch acontece em nenhuma dessas Tasks — alertas vivem só no Postgres, como o design exige.
- **`GET /v1/alerts` (`audit.read`) → tenant da sessão → `SELECT alerts WHERE tenant_id=:t`** →
  Task 13 (`303d15d`).
- **`PATCH /v1/alerts/{id}` (`alerts.manage`) → valida tenant da sessão (RLS + filtro explícito) →
  atualiza `status`/`resolved_by`/`resolved_at`** → Task 14 (`ece8eae`), reforçado pelo RLS da
  Task 1 e pelo teste de isolamento da Task 16.

### Testes do design → Task(s) que os escreveram

- **Unit: cada regra fixa (limiar certo/errado, janela certa/errada)** → Task 4 (`eff5731`,
  `backend/tests/unit/test_detection_rules.py`).
- **Integration: job cria alerta ao ultrapassar o limiar; não cria quando está abaixo** → Task 5
  (`cb59aec`).
- **Integration: não duplica alerta enquanto o anterior segue aberto/reconhecido** → Task 6
  (`b67131c`).
- **Integration: cria um novo alerta depois que o anterior foi resolvido** → Task 7 (`e4e94d7`).
- **Integration: `GET /v1/alerts` respeita `audit.read`; tenant sempre da sessão** → Task 13
  (`303d15d`).
- **Integration: `PATCH` respeita `alerts.manage`; tenant sempre da sessão; `PATCH` em alerta de
  outro tenant retorna 404** → Task 14 (`ece8eae`).
- **Isolamento (bloqueante): RLS deny-by-default na tabela `alerts`** → Task 15 (`cd226d2`,
  `backend/tests/isolation/test_alerts_rls_deny_by_default.py` — mesmo padrão de "SELECT sem
  filtro de aplicação retorna vazio" das fases anteriores).
- **Isolamento (bloqueante): tenant A nunca vê nem consegue dar `PATCH` em alerta de tenant B via
  API** → Task 16 (`ef07697`, `backend/tests/isolation/test_alerts_cross_tenant.py`).
- **Frontend: página `/alertas` — lista, troca de status, estados de erro/vazio** → Task 20
  (`8a4c916`, `frontend/app/alertas/page.test.tsx`).

Todos os pontos das seções "Componentes", "Fluxo de dados" e "Testes" acima têm Task e commit
correspondentes nas Tasks 1-21. Nenhum item ficou sem rastro.

### Premissa sobre a role `lordam_tenant_lookup` — documentada e justificada

Este design (seção "Job de avaliação") previa reaproveitar "a mesma forma de descobrir tenants que
`run_retention_for_all_tenants` já usa" — mas essa função roda sem `BYPASSRLS` e sem
`app.current_tenant_id` setado contra uma tabela com `FORCE ROW LEVEL SECURITY`, logo sempre
retornaria 0 linhas (o mesmo problema de "ovo e galinha" da Fase 1/2, nunca coberto por teste
próprio). Copiar esse padrão literalmente tornaria a Fase 3 inteira um no-op silencioso em
produção. A decisão de abrir uma role mínima e dedicada `lordam_tenant_lookup`
(`GRANT SELECT (id, is_active) ON tenants`, nada mais), seguindo o precedente já estabelecido por
`lordam_login_lookup`/`lordam_api_key_lookup`, está registrada e justificada na Tabela de
Premissas (`docs/plans/2026-12-29-fase3-deteccao-implementacao.md`, seção "0. Premissas e decisões
de implementação", linha 15) e implementada pelas Tasks 2 (`f7e7be8`), 3 (`941a2e6`) e 17
(`351fbbd`, propagação da variável de ambiente nova para os jobs `test`/`isolation` do CI). A
Task 8 (`b6896fe`) e a Task 9 (`d220d39`) incluem o teste de integração ponta a ponta que
confirma que o job efetivamente encontra os tenants ativos — o mesmo teste que, segundo a
Premissa, teria pego o gap caso o padrão antigo tivesse sido copiado sem essa mudança.

### YAGNI — confirmação de que nada foi implementado fora de escopo

Revisão do código resultante das Tasks 1-21 confere que nenhum dos itens listados em
"YAGNI — fora de escopo nesta Fase 3" foi construído:

- **Notificações externas (e-mail/Slack/webhook)**: não há nenhuma referência a SMTP, Slack ou
  webhook em `backend/app/`; o job (Tasks 5-9) só escreve na tabela `alerts`.
- **Regras configuráveis por tenant**: `detection_rules.py` (Task 4) é uma lista Python hardcoded
  de `DetectionRule`; não existe tabela, coluna ou endpoint que permita a um tenant ajustar
  limiar/janela.
- **Correlação entre tipos de evento diferentes**: cada regra (Task 4) conta um único
  `event_type` por vez (`WHERE event_type = :e`); nenhuma Task cruza, por exemplo, login falho com
  MFA falho do mesmo usuário.
- **Granularidade por alvo específico (mesmo e-mail/IP)**: a contagem do job (Task 5) é
  `COUNT(*) ... WHERE tenant_id=:t AND event_type=:e`, agregada pelo tenant inteiro — nenhum filtro
  por e-mail ou IP específico em nenhuma Task.
- **Qualquer item de EDR/NDR/SOAR/IA/Active Defense/Cloud Security/Compliance Center/Portal do
  Cliente/modelo comercial**: nenhum desses componentes aparece em nenhuma das Tasks 1-21.
- **`auth.token_invalid` como gatilho de regra**: ausente de `DETECTION_RULES` (Task 4); o
  comentário no próprio código (`app/core/detection_rules.py`) registra o motivo.
- **`seed.py::PERMISSIONS`**: a Task 11 (`8e07ea0`) adicionou `alerts.manage` apenas a
  `ROLE_PERMISSIONS` em `app/core/rbac.py`, exatamente como decidido na Tabela de Premissas; o
  catálogo vestigial em `seed.py` não foi tocado.

Checklist completo: design da Fase 3 implementado integralmente pelas Tasks 1-21, sem excesso de
escopo.
