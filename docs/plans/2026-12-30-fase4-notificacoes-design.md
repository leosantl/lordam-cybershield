# Fase 4: Notificações de Alertas — Design

**Data:** 2026-12-30
**Status:** Aprovado para planejamento de implementação

## Contexto

A Fase 3 entregou detecção baseada em limiar e a página `/alertas`, mas deixou um YAGNI explícito: ninguém é avisado quando um alerta é criado — depende de alguém abrir a página. A Fase 4 fecha esse loop operacional com notificação por e-mail.

Construída sobre:
- Fase 1: fundação segura (multi-tenancy, IAM/MFA/RBAC, API Gateway, cofre de segredos, auditoria hash-encadeada)
- Fase 2: SIEM-lite (captura de telemetria, OpenSearch por tenant, busca/retenção, página `/siem`)
- Fase 3: detecção/alertas (`alerts` com RLS, 3 regras fixas, dedup "um alerta por onda", `GET`/`PATCH /v1/alerts`, página `/alertas`)

Multi-tenancy e isolamento por tenant seguem obrigatórios em qualquer dado/funcionalidade nova, por precedente direto das Fases 1-3.

## 1. Visão geral e arquitetura

Padrão escolhido: **fila na tabela, não envio inline**. Quando um alerta é criado (job de detecção) ou muda de status (`PATCH /v1/alerts/{id}`), o sistema não tenta enviar o e-mail na hora — grava uma ou mais linhas em `notifications` com status `"pendente"` (uma por destinatário). Um job periódico novo (mesmo padrão APScheduler dos jobs de detecção/retenção, a cada 2 minutos) varre `notifications` pendentes/falhadas, tenta enviar via SMTP, e atualiza o status.

Por quê: o caminho que cria/atualiza o alerta nunca fica refém da latência ou de uma falha do SMTP (mesma filosofia de resiliência do job de detecção — falha de um tenant/notificação não trava os outros); retry fica centralizado num único lugar; sem fila externa (Redis/RabbitMQ) — YAGNI dado o volume esperado.

**Retry:** 3 tentativas no total, com espaçamento mínimo de 5 minutos entre tentativas. Após a 3ª falha, status vira `"falhou_definitivo"` e para de ser reprocessado.

## 2. Modelo de dados

```
notifications
  id              uuid, pk
  tenant_id       uuid, not null (FK tenants)
  alert_id        uuid, not null (FK alerts)
  recipient_email string, not null   -- snapshot do e-mail no momento do enqueue
  event_type      string, not null   -- "criado" | "reconhecido" | "resolvido"
  status          string, not null, default "pendente"
                   -- "pendente" | "enviado" | "falhou" | "falhou_definitivo"
  retry_count     int, not null, default 0
  last_attempt_at timestamp, nullable
  created_at      timestamp, not null, default now()
```

- `FORCE ROW LEVEL SECURITY` + policy `tenant_isolation_notifications`, idêntico a `alerts`. `GRANT SELECT, INSERT, UPDATE` (sem DELETE — histórico permanente, sem job de retenção específico, YAGNI).
- `recipient_email` é snapshot (não FK para `users`) — histórico correto mesmo se o usuário for removido ou trocar de e-mail depois.
- `event_type` guarda qual gatilho gerou a notificação — usado no corpo do e-mail e no badge da UI.
- O job de retry usa `list_active_tenant_ids()` (role `lordam_tenant_lookup`, já existente) para iterar tenants ativos, define `app.current_tenant_id`, processa notificações daquele tenant, comita, segue para o próximo — nenhuma role de banco nova.

## 3. Fluxo de disparo e job de retry

**Enqueue (duas integrações pontuais):**
1. **Criação de alerta** (`detection_job.py`): logo após um novo `Alert` ser efetivamente criado (não nas atualizações de `event_count`/`last_seen` da dedup) — uma linha por destinatário, `event_type="criado"`.
2. **Mudança de status** (`PATCH /v1/alerts/{id}`): quando o status muda de fato para `"reconhecido"` ou `"resolvido"` — uma linha por destinatário, `event_type` igual ao novo status. Sem mudança de status real → sem enqueue.

**Destinatários:** usuários do tenant com papel `administrador` ou `analista` (os mesmos com `alerts.manage`), e-mail resolvido e salvo como snapshot no momento do enqueue.

**Job `notification_dispatch_job.py`** (APScheduler, intervalo de 2 minutos):
- Itera tenants ativos via `list_active_tenant_ids()`.
- Por tenant: busca notificações com `status IN ("pendente","falhou")`, `retry_count < 3`, e `last_attempt_at` nulo ou há mais de 5 minutos.
- Por notificação: tenta enviar via SMTP (try/except isolado por item). Sucesso → `status="enviado"`. Falha → `retry_count += 1`, `last_attempt_at=now()`, `status="falhou"` (ou `"falhou_definitivo"` na 3ª falha).
- Commit por tenant, mesmo padrão dos jobs de detecção/retenção.

**SMTP:** novas env vars `SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM`, mesmo padrão de configuração via env var já usado no projeto. Mais `APP_BASE_URL` (nova, ex. `http://localhost:3000` em dev) para montar o link `${APP_BASE_URL}/alertas` no corpo do e-mail — string simples, sem role de banco.

**Conteúdo do e-mail:** texto simples (sem HTML/template engine — YAGNI), com nome do tenant, regra do alerta, novo status (um texto por `event_type`), e o link para `/alertas`.

## 4. API e UI

Sem endpoint novo. `AlertOut` (devolvido por `GET /v1/alerts`) ganha um campo `last_notification_status` (`"enviado" | "pendente" | "falhou" | "falhou_definitivo" | null`), calculado a partir da notificação mais recente daquele alerta.

- Nenhuma mudança em `rbac.py` — a leitura do status de notificação está dentro do `GET /v1/alerts` já protegido por `audit.read`.
- Isolamento: o join com `notifications` acontece dentro do mesmo contexto de tenant já ativo na rota — RLS cobre os dois lados automaticamente.

**Frontend (`/alertas`):** badge de texto simples por linha (mesmo estilo visual dos badges de status já existentes): "Enviado" / "Pendente" / "Falhou" / "Falhou definitivo" / sem badge se `null`. Sem tela nova, sem rota de API nova no frontend.

## 5. Testes e YAGNI

**Testes (TDD tarefa por tarefa, builder + task-reviewer, mesmo padrão das Fases 2/3):**
- Unitários: lógica do job de retry (incremento de `retry_count`, janela de 5 min, transição para `"falhou_definitivo"` na 3ª falha), envio SMTP mockado.
- Integração: enqueue na criação de alerta e na mudança de status; nenhum enqueue quando o PATCH não muda o status de fato.
- Isolamento (bloqueante, mesmo Milestone-padrão das fases anteriores): `notifications` com RLS deny-by-default; tenant A nunca vê notificação/`last_notification_status` de tenant B via `GET /v1/alerts`.

**YAGNI — fora de escopo desta fase, confirmado:**
- Canal webhook/Slack (só e-mail).
- Lista de destinatários configurável por tenant (usa o RBAC existente).
- Corpo de e-mail em HTML/template engine (texto simples).
- Notificação em qualquer mudança de alerta além de criado/reconhecido/resolvido.
- Fila externa (Redis/RabbitMQ) ou retry infinito — só o sweep job com 3 tentativas.
- Tela dedicada de histórico de notificações — fica só o badge na página `/alertas`.
- Preferência de notificação por usuário (opt-out).

Capacidades fora de escopo da plataforma como um todo, confirmadas nas Fases 2/3 e ainda válidas: EDR/NDR/SOAR/IA/Active Defense/Cloud Security/Compliance Center/Portal do Cliente/modelo comercial.

## 6. Checklist final de rastreabilidade (Task 19 do plano de implementação)

Conferência item a item contra as seções 1-4 deste design, confirmando a Task correspondente em `docs/plans/2026-12-30-fase4-notificacoes-implementacao.md` (Tasks 1-18, todas commitadas na branch `feat/fase4-notificacoes`):

**Seção 1 — Visão geral e arquitetura:**
- Fila na tabela (`notifications`, status `"pendente"` inicial), não envio inline → Task 1 (modelo + migração `0019`).
- Dois pontos de enqueue pontuais, na mesma transação/contexto de tenant já ativo → Task 5 (`detection_job.py`, só na criação de `Alert` novo) e Task 6 (`PATCH /v1/alerts/{id}`, só na mudança real de status).
- Job periódico novo, mesmo padrão APScheduler/`list_active_tenant_ids()` dos jobs de detecção/retenção, a cada 2 minutos → Task 9 (`dispatch_pending_notifications_for_tenant`), Task 13 (`run_notification_dispatch_for_all_tenants`), Task 14 (agendamento `interval, minutes=2`).
- Retry: 3 tentativas, espaçamento mínimo de 5 minutos, `"falhou_definitivo"` após a 3ª falha → Task 10 (incrementa `retry_count`/`"falhou"`), Task 11 (3ª falha → `"falhou_definitivo"`, para de tentar), Task 12 (janela mínima de 5 minutos respeitada).

**Seção 2 — Modelo de dados:**
- Colunas `id`/`tenant_id`/`alert_id`/`recipient_email`/`event_type`/`status`/`retry_count`/`last_attempt_at`/`created_at` → Task 1.
- `FORCE ROW LEVEL SECURITY` + policy `tenant_isolation_notifications`, `GRANT SELECT, INSERT, UPDATE` (sem DELETE) → Task 1.
- `recipient_email` como snapshot (sem FK para `users`) → Task 1 (coluna `String(255)`, não FK) e Task 3 (`enqueue_notification` resolve e grava o e-mail no momento do enqueue).
- Job de retry usa `list_active_tenant_ids()` (role `lordam_tenant_lookup` já existente, nenhuma role nova) → Task 13.

**Seção 3 — Fluxo de disparo e job de retry:**
- Enqueue na criação de alerta, `event_type="criado"`, nunca no branch de dedup → Task 5.
- Enqueue na mudança real de status, `event_type` igual ao novo status (`"reconhecido"`/`"resolvido"`), sem enqueue se o status não muda → Task 6.
- Destinatários = `administrador`/`analista` (mesmos papéis com `alerts.manage`) → Task 3 (`list_alert_recipient_emails`).
- Job `notification_dispatch_job.py`: itera tenants ativos, filtra `status IN ("pendente","falhou")` + `retry_count < 3` + janela de 5 min, try/except isolado por item, commit por tenant → Tasks 9, 10, 11, 12, 13.
- SMTP genérico via env vars (`SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM`) e `APP_BASE_URL` para o link no corpo do e-mail → Task 2 (`Settings`), Task 7 (`build_email_body`), Task 8 (`send_email` via SMTP mockado).
- Conteúdo em texto simples, variando por `event_type`, com link para `/alertas` → Task 7.

**Seção 4 — API e UI:**
- `AlertOut.last_notification_status` via notificação mais recente (`DISTINCT ON`), sem endpoint novo, sem mudança em `rbac.py`, RLS cobrindo os dois lados do join → Task 15.
- Badge de texto na página `/alertas` ("Enviado"/"Pendente"/"Falhou"/"Falhou definitivo"/sem badge se `null`), sem tela nova, sem rota de API nova no frontend → Task 18.

**Premissa de "nenhuma role Postgres nova" (documentada no cabeçalho do plano de implementação, item 1 da tabela "Premissas e decisões"):** confirmada — `list_alert_recipient_emails` (Task 3) roda sempre dentro de uma sessão que já está no contexto de tenant certo (loop por tenant de `run_detection_for_all_tenants`, ou `get_db` autenticado em `PATCH /v1/alerts/{id}`), diferente das Fases 2/3 (`lordam_login_lookup`/`lordam_api_key_lookup`/`lordam_retention_lookup`/`lordam_tenant_lookup`), que existem para resolver um problema de "ovo e galinha" (tenant ainda desconhecido) que não ocorre em nenhum dos dois pontos de enqueue desta fase. O job de dispatch (Task 13) reutiliza `list_active_tenant_ids()`, já existente desde a Fase 3, sem role nova adicional.

**YAGNI (seção 5 acima) — confirmado que nada foi implementado além do escopo:**
- Nenhum canal webhook/Slack: `email_client.py` só tem `smtplib`/SMTP.
- Nenhuma lista de destinatários configurável por tenant: destinatários vêm só do RBAC existente (`administrador`/`analista`).
- Nenhum HTML/template engine: `build_email_body` devolve texto simples (f-string).
- Nenhuma notificação além de `"criado"`/`"reconhecido"`/`"resolvido"`: `event_type` só é gravado nesses três pontos (Tasks 5 e 6).
- Nenhuma fila externa (Redis/RabbitMQ) nem retry infinito: fila é a própria tabela `notifications`, retry limitado a 3 tentativas (`_MAX_ATTEMPTS = 3`).
- Nenhuma tela dedicada de histórico de notificações: só o badge na tabela já existente de `/alertas` (Task 18).
- Nenhuma preferência de notificação por usuário (opt-out): não há coluna/endpoint para isso em `notifications`/`users`.

**Gate de isolamento multi-tenant (M9, bloqueante):** `pytest tests/isolation -v` — 19/19 passed, incluindo os 2 testes novos desta fase (`test_notifications_rls_deny_by_default.py`, Task 16; `test_notifications_cross_tenant.py`, Task 17) — verificado em 2026-12-30 antes deste commit.
