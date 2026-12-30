# Fase 5 — Dashboard executivo: design

## 1. Contexto e objetivo

As Fases 1-4 já fecham o ciclo "capturar → detectar → alertar → notificar": fundação segura e multi-tenant (Fase 1), SIEM-lite com captura/busca de telemetria de autenticação (Fase 2), detecção baseada em limiar e gestão de alertas (Fase 3), e notificação de alertas por e-mail (Fase 4).

A Fase 5 adiciona um **dashboard executivo**: um resumo da postura de segurança do tenant nas **últimas 24 horas**, agregando dados das três fases anteriores (alertas, eventos SIEM, saúde de notificações) em uma única tela. Substitui a página inicial placeholder (`frontend/app/page.tsx`, hoje "Ambiente em configuração").

**Decisão de escopo de negócio:** o usuário confirmou que vai operar a plataforma prestando serviço a múltiplas empresas clientes (modelo MSSP/SOCaaS). O dashboard desta fase é **por tenant** — cada empresa cliente vê só os próprios dados, exatamente como todo o resto da plataforma até aqui. Uma visão consolidada entre tenants, para o operador acompanhar todos os clientes de uma vez, fica registrada como possível fase futura e está **fora do escopo da Fase 5** (exigiria um conceito novo de "superadmin" que a plataforma ainda não tem).

## 2. Decisões confirmadas com o usuário

- **Direção estratégica**: aprofundar a espinha dorsal atual (não abrir fronteiras antes excluídas como EDR/NDR/SOAR/IA/etc.).
- **Dados exibidos**: visão geral de alertas + volume de eventos SIEM + saúde das notificações + postura geral do tenant (todas as quatro opções, combinadas num único resumo).
- **Audiência**: todo usuário autenticado do tenant *deveria* ver — mas resolvido abaixo (Seção 3) para exigir `audit.read`, por causa de um conflito real de RBAC descoberto durante o brainstorm.
- **Visualização**: números e tabelas simples, sem biblioteca de gráficos nova (frontend hoje não tem nenhuma).
- **Período**: últimas 24 horas, fixo, sem seletor configurável.
- **Rota**: substitui `/` (hoje placeholder), dentro do layout `(dashboard)` já existente mas ainda não usado por nenhuma página real.
- **Arquitetura do endpoint**: único endpoint com degradação parcial (não três endpoints separados, não job periódico com snapshot).
- **Escopo cross-tenant**: fora de escopo desta fase (ver Seção 1).

## 3. Conflito de RBAC descoberto e resolvido

O papel `cliente` tem **zero permissões** hoje (`app/core/rbac.py`: `"cliente": set()`), então não consegue ver alertas (`audit.read`) nem eventos SIEM (`audit.read`) em nenhum lugar da plataforma. Isso conflita com a intenção inicial de "todo usuário autenticado vê o mesmo dashboard".

**Resolvido**: o dashboard exige `audit.read`, a mesma regra que já governa `GET /v1/alerts` e `GET /v1/siem/events`. `administrador`/`analista` veem; `cliente` recebe 403 (frontend mostra mensagem de acesso negado, não cards vazios). Nenhuma permissão nova é criada.

## 4. Arquitetura

**Backend**: novo endpoint `GET /v1/dashboard/summary`, protegido por `require_permission("audit.read")`, em `backend/app/api/v1/dashboard.py` (router novo). Sem tabela nova, sem migração. Três agregações, todas no contexto de tenant da sessão autenticada (RLS cobre o isolamento):

1. **Alertas por status** (Postgres): `SELECT status, count(*) FROM alerts WHERE created_at >= :desde GROUP BY status`, `:desde = agora - 24h`.
2. **Eventos SIEM** (OpenSearch): reaproveita `search_tenant_events(tenant_id=..., date_from=agora-24h, limit=0)` (já existe da Fase 2) — só o `total`, sem os hits.
3. **Notificações por status** (Postgres): `SELECT status, count(*) FROM notifications WHERE created_at >= :desde GROUP BY status`, mesma janela.

**Degradação parcial**: se `search_tenant_events` levantar `OpenSearchUnavialableError`, o campo de eventos SIEM retorna indicador de indisponibilidade (`siem_unavailable=True`, `siem_event_count=None`); alertas e notificações continuam normalmente — o dashboard não cai inteiro por uma fonte de dado fora do ar.

**Schema** (`backend/app/schemas/dashboard.py`):

```python
class AlertCounts(BaseModel):
    aberto: int = 0
    reconhecido: int = 0
    resolvido: int = 0

class NotificationCounts(BaseModel):
    pendente: int = 0
    enviado: int = 0
    falhou: int = 0
    falhou_definitivo: int = 0

class DashboardSummaryOut(BaseModel):
    period_hours: int = 24
    alerts: AlertCounts
    notifications: NotificationCounts
    siem_event_count: int | None
    siem_unavailable: bool = False
```

`siem_unavailable: bool` separado de `siem_event_count: None` evita ambiguidade entre "zero eventos" (`0`) e "não conseguimos contar" (`None` + `True`).

**Frontend**: `frontend/app/page.tsx` vira client component, busca o endpoint ao montar (mesmo padrão de `app/alertas/page.tsx`/`app/siem/page.tsx`). Três cards de números simples:
- "Alertas (24h)": Abertos / Reconhecidos / Resolvidos, reaproveitando `statusBadgeClass` de `/alertas`.
- "Eventos SIEM (24h)": total, ou "Indisponível" se `siem_unavailable=true`.
- "Notificações (24h)": Pendente / Enviado / Falhou / Falhou definitivo, reaproveitando `NOTIFICATION_STATUS_LABEL`/`notificationBadgeClass` da Fase 4.

Se a chamada retornar 403, a página mostra "Nenhum módulo disponível para o seu perfil" em vez de cards vazios. O layout `(dashboard)` ganha um item de nav "Visão geral" apontando para `/`.

## 5. Testes

**Backend**: `tests/unit/test_dashboard_schemas.py` (round-trip, defaults zerados); `tests/integration/test_dashboard_endpoint.py` (contagens corretas, janela de 24h, 403 para `cliente`, degradação parcial com mock de `OpenSearchUnavailableError`); `tests/isolation/test_dashboard_cross_tenant.py` (bloqueante — tenant A nunca vê contagens de tenant B).

**Frontend**: `app/page.test.tsx` (cards com dados, estado "Indisponível", mensagem de 403).

## 6. YAGNI (fora de escopo desta fase)

- Seletor de período (24h/7d/30d) — fixo em 24h.
- Biblioteca de gráficos / tendência visual ao longo do tempo.
- Vista consolidada cross-tenant para o operador — fase futura (Seção 1).
- Permissão `dashboard.view` dedicada — reaproveita `audit.read`.
- Cache/materialização do resumo via job periódico — consulta sempre ao vivo.
- Exportação (PDF/CSV) do resumo.

## 7. Checklist final de rastreabilidade (pós-implementação)

Confirmação, item a item, de que cada decisão de design deste documento tem uma Task correspondente em `docs/plans/2026-12-30-fase5-dashboard-implementacao.md` (commits na branch `feat/fase5-dashboard`), e de que nenhum item do YAGNI (Seção 6) foi implementado.

### Seção 2 — Decisões confirmadas com o usuário

| Decisão | Task(s) | Commit(s) |
|---|---|---|
| Direção estratégica: aprofundar a espinha dorsal atual, sem abrir fronteiras novas (EDR/NDR/SOAR/IA/etc.) | Todas as Tasks 1-12 — nenhuma introduz capacidade fora de alertas/SIEM/notificações já existentes das Fases 2-4 | `41c5de4`..`6c53fbb` |
| Dados exibidos: alertas + eventos SIEM + notificações + postura geral, combinados num único resumo | Task 3 (alertas), Task 4 (notificações), Task 5 (eventos SIEM), Task 9 (três cards combinados na mesma página) | `328da14`, `ed5388a`, `5e9a99d`, `c68ebcd` |
| Audiência: todo usuário autenticado *deveria* ver, resolvido para exigir `audit.read` | Task 2 (RBAC no endpoint), Task 11 (mensagem de acesso negado em 403), Task 12 (item de nav visível para todo papel, inclusive `cliente`) | `ab6f6c4`, `bc302fa`, `6c53fbb` |
| Visualização: números e tabelas simples, sem biblioteca de gráficos nova | Task 9 (cards de números simples) — confirmado também na checagem de YAGNI abaixo | `c68ebcd` |
| Período: últimas 24h, fixo, sem seletor configurável | Task 3, Task 4, Task 5 (janela `created_at >= agora-24h` fixa em cada agregação) | `328da14`, `ed5388a`, `5e9a99d` |
| Rota: substitui `/`, dentro do layout `(dashboard)` já existente | Task 9 (`app/page.tsx` removido, `app/(dashboard)/page.tsx` criado), Task 12 (nav aponta para `/`) | `c68ebcd`, `6c53fbb` |
| Arquitetura do endpoint: único endpoint com degradação parcial (não três endpoints, não job periódico) | Task 2 (esqueleto único), Task 5 (agregação SIEM), Task 6 (degradação parcial) | `ab6f6c4`, `5e9a99d`, `c7ef9f5` |
| Escopo cross-tenant: fora de escopo desta fase | Task 7 (teste de isolamento bloqueante confirma que o escopo permanece por tenant, sem visão consolidada) | `f5c7b4c` |

### Seção 3 — Conflito de RBAC descoberto e resolvido

| Decisão | Task(s) | Commit(s) |
|---|---|---|
| Dashboard exige `audit.read` (mesma regra de `GET /v1/alerts`/`GET /v1/siem/events`); `administrador`/`analista` veem; `cliente` recebe 403; nenhuma permissão nova criada | Task 2 (`require_permission("audit.read")` no router novo), Task 11 (403 vira mensagem de acesso negado no frontend, não cards vazios), Task 12 (nav incondicional por papel — a página, não a navegação, decide o 403) | `ab6f6c4`, `bc302fa`, `6c53fbb` |

Confirmado por inspeção de `backend/app/core/rbac.py`: `"cliente": set()` permanece inalterado, nenhuma permissão `dashboard.view` ou equivalente foi adicionada a nenhum papel.

### Seção 4 — Arquitetura

| Decisão de arquitetura | Task(s) | Commit(s) |
|---|---|---|
| Schemas `AlertCounts`, `NotificationCounts`, `DashboardSummaryOut` | Task 1 | `41c5de4` |
| Endpoint `GET /v1/dashboard/summary`, router novo `backend/app/api/v1/dashboard.py`, protegido por `require_permission("audit.read")` | Task 2 | `ab6f6c4` |
| Alertas por status (Postgres, janela 24h) | Task 3 | `328da14` |
| Notificações por status (Postgres, janela 24h) | Task 4 | `ed5388a` |
| Eventos SIEM via `search_tenant_events(limit=0)`, só o `total` | Task 5 | `5e9a99d` |
| Degradação parcial (`siem_unavailable=True`, `siem_event_count=None`) quando o OpenSearch está indisponível | Task 6 | `c7ef9f5` |
| Isolamento multi-tenant via RLS (sem filtro explícito de `tenant_id` no código do endpoint) | Task 7 (teste bloqueante) | `f5c7b4c` |
| Frontend: proxy BFF `frontend/app/api/dashboard/summary/route.ts` | Task 8 | `78161ee` |
| Frontend: `app/page.tsx` vira `app/(dashboard)/page.tsx`, client component, três cards de números simples | Task 9 | `c68ebcd` |
| Card "Eventos SIEM (24h)" mostra "Indisponível" quando `siem_unavailable=true` | Task 10 | `5127414` |
| Mensagem de acesso negado em 403 (em vez de cards vazios) | Task 11 | `bc302fa` |
| Item de nav "Visão geral" no layout `(dashboard)`, apontando para `/` | Task 12 | `6c53fbb` |

### Premissa sobre não precisar de migração/role Postgres nova

Confirmado: nenhuma Task desta fase adiciona migração Alembic nova nem role Postgres nova. A premissa está documentada e justificada na Seção 0 ("Premissas e decisões de implementação") de `docs/plans/2026-12-30-fase5-dashboard-implementacao.md` — `get_db` (`app/database.py`) já seta `app.current_tenant_id` a partir da sessão autenticada antes do endpoint rodar, mesmo padrão de `GET /v1/alerts`/`GET /v1/siem/events`, sem o problema de "ovo e galinha" que motivou `lordam_login_lookup`/`lordam_api_key_lookup`/`lordam_retention_lookup`/`lordam_tenant_lookup` nas fases anteriores. Verificado por inspeção: nenhum arquivo novo em `backend/alembic/versions/` foi introduzido por esta fase.

### Seção 6 — YAGNI: nenhum item implementado

| Item fora de escopo | Confirmação |
|---|---|
| Seletor de período (24h/7d/30d) | Não implementado — janela fixa em 24h em todas as agregações (Tasks 3-5), sem nenhum parâmetro de período no endpoint ou na UI |
| Biblioteca de gráficos / tendência visual | Não implementado — `frontend/package.json` não ganhou nenhuma dependência de gráficos; Task 9 usa só números simples em cards |
| Vista consolidada cross-tenant para o operador | Não implementado — Task 7 confirma que o resumo permanece por tenant; nenhum conceito de "superadmin" foi introduzido |
| Permissão `dashboard.view` dedicada | Não implementado — Task 2 reaproveita `audit.read`; `backend/app/core/rbac.py` não ganhou permissão nova |
| Cache/materialização via job periódico | Não implementado — cada chamada ao endpoint recalcula a janela de 24h ao vivo (Seção 0 do plano de implementação) |
| Exportação (PDF/CSV) do resumo | Não implementado — nenhuma rota ou dependência de exportação foi adicionada |
