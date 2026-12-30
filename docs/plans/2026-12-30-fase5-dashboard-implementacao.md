# Fase 5 — Dashboard Executivo — Implementation Plan

**Goal:** Expor um resumo executivo da postura de segurança do tenant nas últimas 24 horas — alertas por status, volume de eventos SIEM e saúde das notificações — num único endpoint novo (`GET /v1/dashboard/summary`) e substituir a página inicial placeholder do frontend por um dashboard real que consome esse endpoint, dentro do layout `(dashboard)` já existente.

**Architecture:** Router novo `backend/app/api/v1/dashboard.py`, protegido por `require_permission("audit.read")` (mesma regra de `GET /v1/alerts`/`GET /v1/siem/events`), que roda três agregações independentes no contexto de tenant já setado pela sessão autenticada (`get_db`, RLS cobre o isolamento — sem filtro explícito de `tenant_id`, sem tabela nova, sem migração): `SELECT status, count(*) ... GROUP BY status` em `alerts` e em `notifications` (Postgres, janela `created_at >= agora-24h`), e `search_tenant_events(tenant_id=..., date_from=agora-24h, limit=0)` (reaproveitado da Fase 2, só o `total`) para o volume SIEM. Se `search_tenant_events` levantar `OpenSearchUnavailableError`, o endpoint continua respondendo 200 com `siem_event_count=None`/`siem_unavailable=True` — nunca cai inteiro por causa do OpenSearch. No frontend, `app/page.tsx` (placeholder, fora do route group) é removido e substituído por `app/(dashboard)/page.tsx` — único jeito de ativar o layout `(dashboard)` (hoje sem nenhuma página real) para a rota `/` sem duas páginas conflitantes na mesma rota — um client component que busca `/api/dashboard/summary` (proxy BFF novo, mesmo padrão de `/api/alerts` e `/api/siem/events`) ao montar e renderiza três cards de números simples; em 403 mostra mensagem de acesso negado em vez de cards vazios. O layout ganha um item de nav "Visão geral" incondicional (visível para todo papel, inclusive `cliente`, que recebe 403 ao acessar o conteúdo).

**Tech Stack:** Reaproveita 100% a stack das Fases 1-4 (Python 3.12 + FastAPI + SQLAlchemy async + PostgreSQL 16 com RLS + OpenSearch + Next.js 16/React 19) — nenhuma dependência nova, nenhuma migração Alembic, nenhuma role Postgres nova, nenhuma biblioteca de gráficos.

---

## 0. Premissas e decisões de implementação (preenchem lacunas do design que não fixam um valor exato)

| Item | Decisão | Motivo |
|---|---|---|
| **Nenhuma migração/role Postgres nova** | `get_db` (`app/database.py`) já seta `app.current_tenant_id` a partir da sessão autenticada ANTES do endpoint rodar — mesmo padrão de `GET /v1/alerts`/`GET /v1/siem/events`. Não há o problema de "ovo e galinha" que justificou `lordam_login_lookup`/`lordam_api_key_lookup`/`lordam_retention_lookup`/`lordam_tenant_lookup` nas fases anteriores: aqui o tenant já é conhecido (vem do JWT da sessão) antes de qualquer query. |
| **Janela de 24h calculada a cada requisição** | `datetime.now(timezone.utc) - timedelta(hours=24)`, sem cache/materialização — consistente com a decisão do design ("consulta sempre ao vivo", YAGNI de job periódico). |
| **`AlertCounts`/`NotificationCounts` construídos via `**{status: count for status, count in rows}`, com `model_config = ConfigDict(extra="forbid")`** | `status` só assume os valores já fixados pelo resto da aplicação (`"aberto"/"reconhecido"/"resolvido"` em `alerts`, Fase 3; `"pendente"/"enviado"/"falhou"/"falhou_definitivo"` em `notifications`, Fase 4) — nenhum deles vem de input externo, então um `status` inesperado nunca deveria ocorrer em produção. **Correção aplicada nesta revisão do plano**: o comportamento padrão do Pydantic v2 para chaves extras é `extra="ignore"` (descarta silenciosamente), não `"forbid"` — confirmado experimentalmente (`BaseModel(**{"a": 1, "c": 99})` não levanta erro). Sem `extra="forbid"` explícito, um `status` inesperado (bug, migração futura, edição manual no banco) seria **descartado em silêncio** da contagem do dashboard, em vez de quebrar visivelmente — o oposto do que o design pretende e inconsistente com o padrão de falha visível já adotado no projeto (ex. filtro explícito de `tenant_id` em `dispatch_pending_notifications_for_tenant`, Fase 4). Com `extra="forbid"`, um `status` desconhecido levanta `pydantic.ValidationError`, que o FastAPI propaga como 500 — visível em logs e testes, nunca mascarado. |
| **`search_tenant_events(..., limit=0)`** | `size=0` no OpenSearch devolve só `hits.total.value`, sem nenhum hit — exatamente o que o endpoint precisa, sem custo de serializar documentos (já é o comportamento do cliente existente, nenhuma mudança em `app/services/opensearch_client.py`). |
| **Frontend: badges/mapas de rótulo duplicados localmente na nova página** (não extraídos para um módulo compartilhado) | Mesmo padrão já em uso no projeto: `/alertas` e `/siem` cada um já define seus próprios mapas de rótulo/badge (`statusBadgeClass`, `sourceBadgeClass`, etc.) sem nenhum módulo de UI compartilhado (`frontend/lib/` hoje só tem `api.ts`, para chamadas diretas de auth). Introduzir um módulo compartilhado agora é escopo extra não pedido pelo design (YAGNI). |
| **Rota `/` migra de `app/page.tsx` para `app/(dashboard)/page.tsx`** | É o único jeito de ativar o layout `(dashboard)` (hoje existente mas sem nenhuma página real) para a rota raiz: Next.js App Router não permite duas páginas (`app/page.tsx` e `app/(dashboard)/page.tsx`) resolvendo a mesma rota `/` ao mesmo tempo — o arquivo antigo é removido na mesma Task que cria o novo, nunca coexistem. |
| **Item de nav "Visão geral" fora do bloco condicional por `role`** | Ao contrário de "Saude dos agentes"/"SIEM"/"Alertas"/"Gerenciar usuarios" (visíveis só para `administrador`/`analista`), "Visão geral" é visível para todo papel autenticado, inclusive `cliente` — é a própria página que decide mostrar a mensagem de acesso negado (403), não a navegação. |
| **Nenhuma mudança em `.github/workflows/ci.yml`** | Consequência direta dos dois primeiros itens: sem role/migração nova, nenhuma `DATABASE_URL_*` nova é necessária. Os 5 checks obrigatórios já existentes (`lint`, `test`, `isolation`, `dependency-scan`, `secret-scan`) cobrem o backend desta fase sem nenhum ajuste. Testes de frontend (Vitest) continuam fora do CI — gap pré-existente das Fases 1-4, fora de escopo desta fase. |

---

## Convenções gerais

- Todo comando é executado a partir da raiz do repositório `/home/user/lordam-cybershield`, salvo indicação contrária.
- Testes de backend: `cd backend && pytest <path> -v`. Testes de frontend: `cd frontend && npm test -- <path>`.
- Cada Task termina com commit próprio (`git commit`), nunca commitar segredos reais.
- Nenhuma Task desta fase implementa seletor de período, biblioteca de gráficos, visão cross-tenant para o operador MSSP, permissão `dashboard.view` dedicada, cache/job periódico de materialização do resumo, ou exportação (PDF/CSV) — YAGNI explícito da Seção 6 de `docs/plans/2026-12-30-fase5-dashboard-design.md`.
- Pré-requisito de ambiente (já atendido, conforme o pedido): Postgres/OpenSearch rodando via `docker compose -f infra/docker-compose.yml up -d db opensearch` (ou `make up`), `.venv` do backend em `backend/.venv`, frontend com Vitest configurado.

---

## Milestone M1 — Schemas do resumo

### Task 1: `AlertCounts`, `NotificationCounts`, `DashboardSummaryOut`

**Files:**
- Create: `backend/app/schemas/dashboard.py`
- Test: `backend/tests/unit/test_dashboard_schemas.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_dashboard_schemas.py
import pytest
from pydantic import ValidationError

from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts


def test_alert_counts_defaults_to_zero():
    counts = AlertCounts()
    assert counts.aberto == 0
    assert counts.reconhecido == 0
    assert counts.resolvido == 0


def test_notification_counts_defaults_to_zero():
    counts = NotificationCounts()
    assert counts.pendente == 0
    assert counts.enviado == 0
    assert counts.falhou == 0
    assert counts.falhou_definitivo == 0


def test_alert_counts_rejects_unexpected_status_instead_of_silently_dropping_it():
    # Pydantic v2 ignora chaves extras por padrao -- sem extra="forbid" este
    # teste passaria com o status desconhecido simplesmente descartado, o
    # que mascararia um bug em vez de quebrar visivelmente.
    with pytest.raises(ValidationError):
        AlertCounts(**{"aberto": 1, "status_desconhecido": 99})


def test_notification_counts_rejects_unexpected_status_instead_of_silently_dropping_it():
    with pytest.raises(ValidationError):
        NotificationCounts(**{"enviado": 1, "status_desconhecido": 99})


def test_dashboard_summary_out_roundtrip_with_siem_available():
    summary = DashboardSummaryOut(
        alerts=AlertCounts(aberto=2, reconhecido=1, resolvido=3),
        notifications=NotificationCounts(pendente=1, enviado=4),
        siem_event_count=42,
    )
    assert summary.period_hours == 24
    assert summary.siem_unavailable is False
    assert summary.alerts.aberto == 2
    assert summary.notifications.enviado == 4
    assert summary.siem_event_count == 42


def test_dashboard_summary_out_allows_siem_event_count_none_when_unavailable():
    summary = DashboardSummaryOut(
        alerts=AlertCounts(), notifications=NotificationCounts(),
        siem_event_count=None, siem_unavailable=True,
    )
    assert summary.siem_event_count is None
    assert summary.siem_unavailable is True
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_dashboard_schemas.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.schemas.dashboard'`

**Step 3: Write minimal implementation**
```python
# backend/app/schemas/dashboard.py
from pydantic import BaseModel, ConfigDict


class AlertCounts(BaseModel):
    # extra="forbid": um status inesperado deve quebrar visivelmente (ver
    # Secao 0 do plano), nunca ser descartado em silencio -- comportamento
    # padrao do Pydantic v2 e extra="ignore", entao isto precisa ser
    # explicito.
    model_config = ConfigDict(extra="forbid")

    aberto: int = 0
    reconhecido: int = 0
    resolvido: int = 0


class NotificationCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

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

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_dashboard_schemas.py -v`
Expected: PASS (6 testes)

**Step 5: Commit**
`git commit -m "feat: schemas do resumo do dashboard executivo"`

---

## Milestone M2 — Endpoint: esqueleto e RBAC

### Task 2: `GET /v1/dashboard/summary` com `require_permission("audit.read")`

**Files:**
- Create: `backend/app/api/v1/dashboard.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_dashboard_endpoint.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_dashboard_endpoint.py
def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/dashboard/summary")
    assert resp.status_code == 403


def test_administrador_sees_summary_with_default_shape(client_tenant_a):
    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["period_hours"] == 24
    assert body["alerts"] == {"aberto": 0, "reconhecido": 0, "resolvido": 0}
    assert body["notifications"] == {"pendente": 0, "enviado": 0, "falhou": 0, "falhou_definitivo": 0}


def test_analista_can_also_see_summary(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/dashboard/summary")
    assert resp.status_code == 200
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -v`
Expected: FAIL com 404 (rota `/v1/dashboard/summary` ainda não existe)

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/dashboard.py
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
async def get_summary(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    return DashboardSummaryOut(
        alerts=AlertCounts(),
        notifications=NotificationCounts(),
        siem_event_count=0,
        siem_unavailable=False,
    )
```

`backend/app/main.py` (dois pontos novos, mesmo padrão dos routers já registrados):
```python
from app.api.v1.dashboard import router as dashboard_router
```
```python
app.include_router(dashboard_router)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -v`
Expected: PASS (3 testes)

**Step 5: Commit**
`git commit -m "feat: esqueleto de GET /v1/dashboard/summary com RBAC audit.read"`

---

## Milestone M3 — Agregação de alertas (Postgres)

### Task 3: Contagem de alertas por status nas últimas 24h

**Files:**
- Modify: `backend/app/api/v1/dashboard.py`
- Modify: `backend/tests/integration/test_dashboard_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_dashboard_endpoint.py`:
```python
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert


async def _insert_alert(tenant_id, *, status="aberto"):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status=status,
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.commit()
        return str(alert.id)


@pytest.mark.asyncio
async def test_alert_counts_by_status_within_24h(client_tenant_a, tenant_a):
    await _insert_alert(tenant_a.id, status="aberto")
    await _insert_alert(tenant_a.id, status="aberto")
    await _insert_alert(tenant_a.id, status="resolvido")

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    assert resp.json()["alerts"] == {"aberto": 2, "reconhecido": 0, "resolvido": 1}


@pytest.mark.asyncio
async def test_alert_counts_exclude_alerts_older_than_24h(client_tenant_a, tenant_a):
    old_id = await _insert_alert(tenant_a.id, status="aberto")
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        await session.execute(
            text("UPDATE alerts SET created_at = :old WHERE id = :id"),
            {"old": datetime.now(timezone.utc) - timedelta(hours=25), "id": uuid.UUID(old_id)},
        )
        await session.commit()

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.json()["alerts"] == {"aberto": 0, "reconhecido": 0, "resolvido": 0}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -k alert_counts -v`
Expected: FAIL (`alerts` sempre `{"aberto": 0, "reconhecido": 0, "resolvido": 0}`, independente dos alertas inseridos)

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/dashboard.py
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.models.alert import Alert
from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
async def get_summary(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    desde = datetime.now(timezone.utc) - timedelta(hours=24)

    # RLS restringe ao tenant da sessao, mesmo padrao de GET /v1/alerts --
    # sem filtro explicito de tenant_id.
    alert_rows = (await db.execute(
        select(Alert.status, func.count()).where(Alert.created_at >= desde).group_by(Alert.status)
    )).all()
    alerts = AlertCounts(**{status: count for status, count in alert_rows})

    return DashboardSummaryOut(
        alerts=alerts,
        notifications=NotificationCounts(),
        siem_event_count=0,
        siem_unavailable=False,
    )
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: GET /v1/dashboard/summary agrega alertas por status nas ultimas 24h"`

---

## Milestone M4 — Agregação de notificações (Postgres)

### Task 4: Contagem de notificações por status nas últimas 24h

**Files:**
- Modify: `backend/app/api/v1/dashboard.py`
- Modify: `backend/tests/integration/test_dashboard_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_dashboard_endpoint.py`:
```python
from app.models.notification import Notification


async def _insert_notification(tenant_id, alert_id, *, status="enviado"):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        session.add(Notification(tenant_id=tenant_id, alert_id=uuid.UUID(alert_id), recipient_email="x@x.com",
                                   event_type="criado", status=status))
        await session.commit()


@pytest.mark.asyncio
async def test_notification_counts_by_status_within_24h(client_tenant_a, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    await _insert_notification(tenant_a.id, alert_id, status="enviado")
    await _insert_notification(tenant_a.id, alert_id, status="enviado")
    await _insert_notification(tenant_a.id, alert_id, status="falhou")

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.json()["notifications"] == {"pendente": 0, "enviado": 2, "falhou": 1, "falhou_definitivo": 0}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -k notification_counts -v`
Expected: FAIL (`notifications` sempre zerado, independente das notificações inseridas)

**Step 3: Write minimal implementation**
`backend/app/api/v1/dashboard.py` (import novo + agregação de notificações):
```python
from app.models.notification import Notification
```
```python
@router.get("/summary", response_model=DashboardSummaryOut)
async def get_summary(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    desde = datetime.now(timezone.utc) - timedelta(hours=24)

    alert_rows = (await db.execute(
        select(Alert.status, func.count()).where(Alert.created_at >= desde).group_by(Alert.status)
    )).all()
    alerts = AlertCounts(**{status: count for status, count in alert_rows})

    notification_rows = (await db.execute(
        select(Notification.status, func.count()).where(Notification.created_at >= desde).group_by(Notification.status)
    )).all()
    notifications = NotificationCounts(**{status: count for status, count in notification_rows})

    return DashboardSummaryOut(
        alerts=alerts,
        notifications=notifications,
        siem_event_count=0,
        siem_unavailable=False,
    )
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: GET /v1/dashboard/summary agrega notificacoes por status nas ultimas 24h"`

---

## Milestone M5 — Agregação de eventos SIEM e degradação parcial

### Task 5: `siem_event_count` via `search_tenant_events(limit=0)` (caminho feliz)

**Files:**
- Modify: `backend/app/api/v1/dashboard.py`
- Modify: `backend/tests/integration/test_dashboard_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_dashboard_endpoint.py`:
```python
def test_siem_event_count_within_24h(client_tenant_a, tenant_a):
    from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name

    now = datetime.now(timezone.utc)
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": now.isoformat()})
    get_opensearch_client().indices.refresh(index=_tenant_index_name(str(tenant_a.id)))

    resp = client_tenant_a.get("/v1/dashboard/summary")
    body = resp.json()
    assert body["siem_event_count"] >= 1
    assert body["siem_unavailable"] is False
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -k siem_event_count -v`
Expected: FAIL (`siem_event_count` sempre `0`, hardcoded)

**Step 3: Write minimal implementation**
`backend/app/api/v1/dashboard.py` (import novo + chamada ao OpenSearch):
```python
from app.services.opensearch_client import search_tenant_events
```
```python
    notification_rows = (await db.execute(
        select(Notification.status, func.count()).where(Notification.created_at >= desde).group_by(Notification.status)
    )).all()
    notifications = NotificationCounts(**{status: count for status, count in notification_rows})

    _, siem_event_count = await search_tenant_events(tenant_id=user["tenant_id"], date_from=desde, limit=0)

    return DashboardSummaryOut(
        alerts=alerts,
        notifications=notifications,
        siem_event_count=siem_event_count,
        siem_unavailable=False,
    )
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: GET /v1/dashboard/summary agrega total de eventos siem nas ultimas 24h"`

---

### Task 6: Degradação parcial quando o OpenSearch está indisponível

**Files:**
- Modify: `backend/app/api/v1/dashboard.py`
- Modify: `backend/tests/integration/test_dashboard_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_dashboard_endpoint.py`:
```python
@pytest.mark.asyncio
async def test_siem_unavailable_degrades_gracefully_keeping_alerts_and_notifications(client_tenant_a, tenant_a, monkeypatch):
    import app.api.v1.dashboard as mod
    from app.services.opensearch_client import OpenSearchUnavailableError

    await _insert_alert(tenant_a.id, status="aberto")

    async def _boom(**kwargs):
        raise OpenSearchUnavailableError("down")

    monkeypatch.setattr(mod, "search_tenant_events", _boom)

    resp = client_tenant_a.get("/v1/dashboard/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["siem_event_count"] is None
    assert body["siem_unavailable"] is True
    assert body["alerts"] == {"aberto": 1, "reconhecido": 0, "resolvido": 0}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -k siem_unavailable -v`
Expected: FAIL (`OpenSearchUnavailableError` propaga e vira 500, em vez de 200 com `siem_unavailable=True`)

**Step 3: Write minimal implementation**
`backend/app/api/v1/dashboard.py` (import ajustado + `try/except` em volta da chamada SIEM):
```python
from app.services.opensearch_client import OpenSearchUnavailableError, search_tenant_events
```
```python
    try:
        _, siem_event_count = await search_tenant_events(tenant_id=user["tenant_id"], date_from=desde, limit=0)
        siem_unavailable = False
    except OpenSearchUnavailableError:
        siem_event_count = None
        siem_unavailable = True

    return DashboardSummaryOut(
        alerts=alerts,
        notifications=notifications,
        siem_event_count=siem_event_count,
        siem_unavailable=siem_unavailable,
    )
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_dashboard_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: GET /v1/dashboard/summary degrada parcialmente quando opensearch esta indisponivel"`

---

## Milestone M6 — Isolamento multi-tenant (bloqueante)

### Task 7: Tenant A nunca vê contagens/eventos de tenant B

**Files:**
- Test: `backend/tests/isolation/test_dashboard_cross_tenant.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_dashboard_cross_tenant.py
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


async def _insert_alert(tenant_id, *, status="aberto"):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status=status,
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        alert_id = alert.id
        await session.commit()
        return alert_id


async def _insert_notification(tenant_id, alert_id, *, status="enviado"):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        session.add(Notification(tenant_id=tenant_id, alert_id=alert_id, recipient_email="x@x.com",
                                   event_type="criado", status=status))
        await session.commit()


@pytest.mark.asyncio
async def test_tenant_a_never_sees_tenant_bs_dashboard_counts(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    alert_a = await _insert_alert(tenant_a.id, status="aberto")
    alert_b = await _insert_alert(tenant_b.id, status="aberto")
    await _insert_notification(tenant_a.id, alert_a, status="enviado")
    await _insert_notification(tenant_b.id, alert_b, status="enviado")
    await _insert_notification(tenant_b.id, alert_b, status="falhou")

    now_iso = datetime.now(timezone.utc).isoformat()
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": now_iso})
    index_event_sync(str(tenant_b.id), "security", {"event_type": "auth.login_failed", "created_at": now_iso})
    index_event_sync(str(tenant_b.id), "security", {"event_type": "auth.login_failed", "created_at": now_iso})
    client = get_opensearch_client()
    client.indices.refresh(index=_tenant_index_name(str(tenant_a.id)))
    client.indices.refresh(index=_tenant_index_name(str(tenant_b.id)))

    body_a = client_tenant_a.get("/v1/dashboard/summary").json()
    body_b = client_tenant_b.get("/v1/dashboard/summary").json()

    assert body_a["alerts"]["aberto"] == 1
    assert body_a["notifications"] == {"pendente": 0, "enviado": 1, "falhou": 0, "falhou_definitivo": 0}
    assert body_a["siem_event_count"] == 1

    assert body_b["alerts"]["aberto"] == 1
    assert body_b["notifications"] == {"pendente": 0, "enviado": 1, "falhou": 1, "falhou_definitivo": 0}
    assert body_b["siem_event_count"] == 2
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_dashboard_cross_tenant.py -v`
Expected: Se as Tasks 2-6 já foram aplicadas, este teste já passa (RLS + índice por tenant do OpenSearch já garantem o isolamento) — rode mesmo assim para confirmar, é a suíte bloqueante de isolamento e deve rodar verde antes de qualquer merge.

**Step 3: Write minimal implementation**
N/A — comportamento já garantido pelas Tasks 2-6 (RLS deny-by-default em `alerts`/`notifications` + um índice OpenSearch por tenant em `search_tenant_events`, mesmo padrão já coberto por `tests/isolation/test_alerts_rls_deny_by_default.py`, `tests/isolation/test_notifications_rls_deny_by_default.py` e `tests/isolation/test_siem_events_cross_tenant.py`).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_dashboard_cross_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento bloqueante -- GET /v1/dashboard/summary nunca mistura contagens entre tenants"`

---

## Milestone M7 — Frontend: proxy BFF

### Task 8: `frontend/app/api/dashboard/summary/route.ts`

**Files:**
- Create: `frontend/app/api/dashboard/summary/route.ts`
- Test: `frontend/app/api/dashboard/summary/route.test.ts`

**Step 1: Write the failing test**
```typescript
// frontend/app/api/dashboard/summary/route.test.ts
import { NextRequest } from "next/server";
import { GET } from "./route";

test("forwards Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      period_hours: 24,
      alerts: { aberto: 0, reconhecido: 0, resolvido: 0 },
      notifications: { pendente: 0, enviado: 0, falhou: 0, falhou_definitivo: 0 },
      siem_event_count: 0,
      siem_unavailable: false,
    }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/dashboard/summary", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [, calledInit] = fetchMock.mock.calls[0];
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/dashboard/summary");
  const res = await GET(req);
  expect(res.status).toBe(401);
});

test("forwards 403 from the backend as-is", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: false,
    status: 403,
    json: async () => ({ detail: "permissao negada" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/dashboard/summary", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);
  expect(res.status).toBe(403);

  vi.unstubAllGlobals();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- app/api/dashboard/summary/route.test.ts`
Expected: FAIL (`Cannot find module './route'`)

**Step 3: Write minimal implementation**
```typescript
// frontend/app/api/dashboard/summary/route.ts — proxy server-side: le o
// cookie httpOnly "lordam_session" e repassa como Authorization Bearer; o
// token nunca chega ao JavaScript do navegador (mesmo cuidado de
// frontend/app/api/alerts/route.ts e frontend/app/api/siem/events/route.ts).
import { NextRequest, NextResponse } from "next/server";

export async function GET(req: NextRequest) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/dashboard/summary`;
  const res = await fetch(backendUrl, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- app/api/dashboard/summary/route.test.ts`
Expected: PASS (3 testes)

**Step 5: Commit**
`git commit -m "feat: proxy BFF para GET /v1/dashboard/summary"`

---

## Milestone M8 — Frontend: página `/` dentro do layout `(dashboard)`

### Task 9: Mover `page.tsx` e renderizar os três cards com dados reais

**Files:**
- Delete: `frontend/app/page.tsx`
- Create: `frontend/app/(dashboard)/page.tsx`
- Create: `frontend/app/(dashboard)/page.test.tsx`

**Step 1: Write the failing test**
```tsx
// frontend/app/(dashboard)/page.test.tsx
import { render, screen, waitFor } from "@testing-library/react";
import DashboardPage from "./page";

function mockFetchOnce(response: { ok: boolean; status: number; json: () => Promise<unknown> }) {
  const fetchMock = vi.fn().mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads and renders alert, siem and notification counts on mount", async () => {
  mockFetchOnce({
    ok: true,
    status: 200,
    json: async () => ({
      period_hours: 24,
      alerts: { aberto: 2, reconhecido: 1, resolvido: 3 },
      notifications: { pendente: 1, enviado: 4, falhou: 0, falhou_definitivo: 0 },
      siem_event_count: 57,
      siem_unavailable: false,
    }),
  });

  render(<DashboardPage />);

  await waitFor(() => expect(screen.getByText("2")).toBeInTheDocument());
  expect(screen.getByText("57")).toBeInTheDocument();
  expect(screen.getByText("4")).toBeInTheDocument();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/(dashboard)/page.test.tsx"`
Expected: FAIL (`Cannot find module './page'`)

**Step 3: Write minimal implementation**

Remover `frontend/app/page.tsx` (placeholder "Ambiente em configuração" — nada mais no repositório importa esse arquivo) e criar:

```tsx
// frontend/app/(dashboard)/page.tsx
"use client";
import { useEffect, useState } from "react";

type AlertCounts = { aberto: number; reconhecido: number; resolvido: number };
type NotificationCounts = { pendente: number; enviado: number; falhou: number; falhou_definitivo: number };
type DashboardSummary = {
  period_hours: number;
  alerts: AlertCounts;
  notifications: NotificationCounts;
  siem_event_count: number | null;
  siem_unavailable: boolean;
};

const ALERT_STATUS_LABEL: Record<keyof AlertCounts, string> = {
  aberto: "Abertos",
  reconhecido: "Reconhecidos",
  resolvido: "Resolvidos",
};

const NOTIFICATION_STATUS_LABEL: Record<keyof NotificationCounts, string> = {
  pendente: "Pendente",
  enviado: "Enviado",
  falhou: "Falhou",
  falhou_definitivo: "Falhou definitivo",
};

export default function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const res = await fetch("/api/dashboard/summary");
        if (res.ok) {
          setSummary(await res.json());
        }
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">Visão geral</h1>
        <p className="mt-1 text-sm text-ink-600">
          Postura de segurança do tenant nas últimas 24 horas.
        </p>
      </header>

      {loading && <p className="text-sm text-ink-500">Carregando resumo...</p>}

      {!loading && summary && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Alertas (24h)
            </h2>
            <dl className="mt-3 space-y-2">
              {(Object.keys(summary.alerts) as Array<keyof AlertCounts>).map((status) => (
                <div key={status} className="flex items-center justify-between">
                  <span className="text-sm text-ink-700">{ALERT_STATUS_LABEL[status]}</span>
                  <dd className="text-lg font-semibold text-ink-900">{summary.alerts[status]}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Eventos SIEM (24h)
            </h2>
            <p className="mt-3 text-3xl font-semibold text-ink-900">{summary.siem_event_count}</p>
          </section>

          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Notificações (24h)
            </h2>
            <dl className="mt-3 space-y-2">
              {(Object.keys(summary.notifications) as Array<keyof NotificationCounts>).map((status) => (
                <div key={status} className="flex items-center justify-between">
                  <span className="text-sm text-ink-700">{NOTIFICATION_STATUS_LABEL[status]}</span>
                  <dd className="text-lg font-semibold text-ink-900">{summary.notifications[status]}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      )}
    </main>
  );
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/(dashboard)/page.test.tsx"`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: dashboard executivo substitui a pagina inicial placeholder"`

---

### Task 10: Estado "Indisponível" para eventos SIEM

**Files:**
- Modify: `frontend/app/(dashboard)/page.tsx`
- Modify: `frontend/app/(dashboard)/page.test.tsx`

**Step 1: Write the failing test**
Adicionar a `frontend/app/(dashboard)/page.test.tsx`:
```tsx
test('shows "Indisponível" for SIEM events when siem_unavailable is true', async () => {
  mockFetchOnce({
    ok: true,
    status: 200,
    json: async () => ({
      period_hours: 24,
      alerts: { aberto: 0, reconhecido: 0, resolvido: 0 },
      notifications: { pendente: 0, enviado: 0, falhou: 0, falhou_definitivo: 0 },
      siem_event_count: null,
      siem_unavailable: true,
    }),
  });

  render(<DashboardPage />);
  await waitFor(() => expect(screen.getByText(/indispon[íi]vel/i)).toBeInTheDocument());
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/(dashboard)/page.test.tsx"`
Expected: FAIL (o card de eventos SIEM renderiza `null`, não o texto "Indisponível")

**Step 3: Write minimal implementation**
`frontend/app/(dashboard)/page.tsx` — substituir o card de eventos SIEM:
```tsx
          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Eventos SIEM (24h)
            </h2>
            <p className="mt-3 text-3xl font-semibold text-ink-900">
              {summary.siem_unavailable ? (
                <span className="text-base font-medium text-danger-700">Indisponível</span>
              ) : (
                summary.siem_event_count
              )}
            </p>
          </section>
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/(dashboard)/page.test.tsx"`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: card de eventos siem mostra Indisponivel quando siem_unavailable=true"`

---

### Task 11: Mensagem de acesso negado em 403

**Files:**
- Modify: `frontend/app/(dashboard)/page.tsx`
- Modify: `frontend/app/(dashboard)/page.test.tsx`

**Step 1: Write the failing test**
Adicionar a `frontend/app/(dashboard)/page.test.tsx`:
```tsx
test("shows an access-denied message on 403 instead of empty cards", async () => {
  mockFetchOnce({ ok: false, status: 403, json: async () => ({ detail: "permissao negada" }) });

  render(<DashboardPage />);
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(/nenhum m[óo]dulo dispon[íi]vel para o seu perfil/i)
  );
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/(dashboard)/page.test.tsx"`
Expected: FAIL (`getByRole("alert")` não encontra nada — a página não renderiza nenhuma mensagem em 403, só fica sem cards)

**Step 3: Write minimal implementation**
`frontend/app/(dashboard)/page.tsx` — adicionar estado `forbidden` e o bloco de mensagem:
```tsx
export default function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setForbidden(false);
      try {
        const res = await fetch("/api/dashboard/summary");
        if (res.status === 403) {
          setForbidden(true);
          return;
        }
        if (res.ok) {
          setSummary(await res.json());
        }
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">Visão geral</h1>
        <p className="mt-1 text-sm text-ink-600">
          Postura de segurança do tenant nas últimas 24 horas.
        </p>
      </header>

      {forbidden && (
        <p role="alert" className="rounded-md border border-danger-100 bg-danger-50 px-4 py-3 text-sm text-danger-700">
          Nenhum módulo disponível para o seu perfil.
        </p>
      )}

      {!forbidden && loading && <p className="text-sm text-ink-500">Carregando resumo...</p>}

      {!forbidden && !loading && summary && (
        /* ... grid de cards inalterado (Tasks 9/10) ... */
      )}
    </main>
  );
}
```
(O bloco do `grid` de cards, já escrito nas Tasks 9/10, permanece exatamente como está — só ganha `!forbidden &&` na condição de renderização.)

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/(dashboard)/page.test.tsx"`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: mensagem de acesso negado no dashboard quando o perfil nao tem audit.read"`

---

## Milestone M9 — Frontend: navegação

### Task 12: Item de nav "Visão geral" no layout `(dashboard)`

**Files:**
- Modify: `frontend/app/(dashboard)/layout.tsx`
- Modify: `frontend/app/(dashboard)/layout.test.tsx`

**Step 1: Write the failing test**
Adicionar a `frontend/app/(dashboard)/layout.test.tsx`:
```tsx
test('shows "Visão geral" link pointing to "/" for every role, including cliente', () => {
  const { rerender } = render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.getByRole("link", { name: /vis[ãa]o geral/i })).toHaveAttribute("href", "/");

  rerender(<DashboardLayout role="administrador">{null}</DashboardLayout>);
  expect(screen.getByRole("link", { name: /vis[ãa]o geral/i })).toHaveAttribute("href", "/");
});

test('shows "Visão geral" link even without a role prop', () => {
  render(<DashboardLayout>{null}</DashboardLayout>);
  expect(screen.getByRole("link", { name: /vis[ãa]o geral/i })).toBeInTheDocument();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/(dashboard)/layout.test.tsx"`
Expected: FAIL (`getByRole("link", { name: /visão geral/i })` não encontra nenhum link)

**Step 3: Write minimal implementation**
`frontend/app/(dashboard)/layout.tsx` — adicionar o link como primeiro item de `<nav>`, antes de "Auditoria", fora de qualquer bloco condicional por `role`:
```tsx
        <div className="space-y-1">
          <a
            href="/"
            className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
          >
            Visão geral
          </a>

          <a
            href="/audit"
            className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
          >
            Auditoria
          </a>
```
(resto do arquivo inalterado)

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/(dashboard)/layout.test.tsx"`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: item de nav Visao geral no layout (dashboard), visivel para todo papel"`

---

## Milestone M10 — Checklist final de rastreabilidade

### Task 13: Checklist final contra o design da Fase 5

**Files:**
- Modify: `docs/plans/2026-12-30-fase5-dashboard-design.md` (seção final, só anexar)

**Step 1-4: N/A** (checklist documental, não há código a testar).

**Step 3: Write minimal implementation**
Anexar ao final do design uma seção curta confirmando, item a item, que cada ponto das seções "2. Decisões confirmadas com o usuário", "3. Conflito de RBAC descoberto e resolvido" e "4. Arquitetura" do design tem uma Task correspondente nesta implementação (Tasks 1-12 acima), que a Premissa sobre não precisar de migração/role Postgres nova está documentada e justificada (Seção 0 deste plano), e que nenhum item do "YAGNI (fora de escopo desta fase)" (Seção 6 do design) foi implementado.

**Step 5: Commit**
`git commit -m "docs: checklist de rastreabilidade fase 5 dashboard executivo"`

---

## Depois do plano: workflow de git (mesmo padrão das Fases 2-4)

Branch protection ativa em `main` (5 checks obrigatórios: `lint`, `test`, `isolation`, `dependency-scan`, `secret-scan`):

1. Branch própria para este plano (ex. `docs/fase5-dashboard-plano`), commit deste arquivo, push, abrir PR, aguardar CI verde, squash merge. (O design da Fase 5 já segue esse mesmo fluxo em paralelo, na branch `docs/fase5-dashboard-design`/PR #19 — este plano é commitado numa branch separada, a partir de `main` já com o design mesclado.)
2. Só depois disso, rodar `/turbocharge:build` a partir de `main` atualizada, numa branch própria para a implementação (ex. `feat/fase5-dashboard`), com um PR por fase (ou por Milestone, se preferir granularidade menor) seguindo o mesmo processo de CI verde + squash merge antes de prosseguir para a próxima.
3. Depois do merge final, sincronizar a cópia local de `main` (`git checkout main && git pull`) antes de iniciar qualquer trabalho novo.
