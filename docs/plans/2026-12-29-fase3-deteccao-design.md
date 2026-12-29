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
