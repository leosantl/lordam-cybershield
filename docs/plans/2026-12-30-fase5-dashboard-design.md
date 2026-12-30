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
