# Fase 3 — Detecção/Alertas sobre o SIEM — Implementation Plan

**Goal:** A partir dos `security_events` já coletados na Fase 2, detectar automaticamente rajadas de falhas de autenticação (login, MFA, API key) por tenant via um pequeno conjunto de regras fixas de limiar, materializar isso como **alertas** com ciclo de vida (aberto/reconhecido/resolvido) numa tabela nova `alerts`, e expor isso via `GET /v1/alerts` + `PATCH /v1/alerts/{id}` e uma página `/alertas`, sem notificações externas, sem regras configuráveis por tenant e sem granularidade por alvo específico.

**Architecture:** Um job periódico (APScheduler, mesmo `scheduler` singleton já criado na Fase 2 em `app/jobs/scheduler.py`, novo job registrado a cada 1 minuto) descobre os tenants ativos e, para cada um, avalia 3 regras fixas (`app/core/detection_rules.py`) contando `security_events` no Postgres (`COUNT(*) ... WHERE tenant_id=:t AND event_type=:e AND created_at > now() - window`). Ao ultrapassar o limiar, cria ou atualiza (nunca duplica, enquanto não resolvido) uma linha em `alerts` — nova tabela com o mesmo padrão `FORCE ROW LEVEL SECURITY` deny-by-default de toda tabela tenant-scoped desde a Fase 1. `GET /v1/alerts` (permissão `audit.read`, reaproveitada) e `PATCH /v1/alerts/{id}` (permissão nova `alerts.manage`, concedida a `administrador` e `analista`) seguem o mesmo padrão de tenant-sempre-da-sessão e 404 (nunca 403) cross-tenant já usado em `DELETE /v1/api-keys/{id}`. O frontend ganha uma página `/alertas` (lista + reconhecer/resolver) no mesmo estilo institucional de `/siem`.

**Tech Stack:** Reaproveita 100% a stack das Fases 1/2 (Python 3.12 + FastAPI + SQLAlchemy async + PostgreSQL 16 com RLS + APScheduler + Next.js 16/React 19) — nenhuma dependência nova. A única peça de infraestrutura nova é uma role Postgres mínima e dedicada (`lordam_tenant_lookup`, ver Premissa abaixo), seguindo o precedente já estabelecido por `lordam_login_lookup`/`lordam_api_key_lookup`.

---

## 0. Premissas e decisões de implementação (preenchem lacunas do design que não fixam um valor exato)

| Item | Decisão | Motivo |
|---|---|---|
| **Descoberta de "tenants ativos" pelo job** | Nova role Postgres mínima `lordam_tenant_lookup` (`BYPASSRLS`, `GRANT SELECT (id, is_active) ON tenants` apenas), mesmo padrão de `lordam_login_lookup` (0012) e `lordam_api_key_lookup` (0014) | O design pede para reusar "a mesma forma de descobrir tenants que `run_retention_for_all_tenants` já usa" — mas essa função faz `select(RetentionPolicy)` numa sessão `lordam_app` (sem `BYPASSRLS`) **sem nenhum `app.current_tenant_id` setado antes**; como `retention_policies` tem `FORCE ROW LEVEL SECURITY` (0011), essa consulta sempre retorna 0 linhas — o mesmo problema de "ovo e galinha" já resolvido duas vezes antes (lookup de usuário por e-mail, lookup de ApiKey por hash), mas nunca para descoberta de tenants. Confirmado que `run_retention_for_all_tenants` não tem nenhum teste próprio na suíte (só `run_retention_for_tenant` é testado diretamente) — ou seja, esse gap nunca foi pego. Copiar esse padrão literalmente faria o job de detecção desta fase nunca encontrar nenhum tenant em produção, tornando a Fase 3 inteira um no-op silencioso. A Task 8 desta fase inclui um teste de integração ponta a ponta (`run_detection_for_all_tenants`) que teria pego exatamente esse problema. |
| `status` em `alerts` | `String(20)`, sem `CHECK` constraint nem enum nativo do Postgres | Mesmo padrão de todo campo "status"-like já existente no schema (`RetentionPolicy.resource_type`, `ApiKey.is_active` é booleano mas não há precedente de enum/CHECK em nenhuma tabela da Fase 1/2) — a validação de quais strings são aceitas fica na borda da API (schema Pydantic), não no banco. |
| `PATCH /v1/alerts/{id}` body | `AlertUpdate.status` usa `Literal["reconhecido", "resolvido"]` (Pydantic), nunca aceita `"aberto"` | O design define o ciclo de vida como "nasce aberto → administrador/analista reconhece ou resolve": nunca há uma transição válida de volta para `"aberto"` pela API — só o job de detecção (Task 9) atribui esse valor, na criação. |
| Commit dentro de `evaluate_rule_for_tenant` | A função só dá `flush()`; quem decide o `commit()`/`rollback()` é o chamador (`run_detection_for_all_tenants`, por tenant) | Ao contrário de `run_retention_for_tenant` (que comita internamente por causa do `DELETE` + espelhamento no OpenSearch, um desvio já documentado em `retention_job.py`), aqui não há necessidade de commit parcial: cada tenant, com suas 3 regras, deve ser avaliado numa única transação atômica — se uma regra falhar no meio, nenhuma alteração daquele tenant fica persistida pela metade. |
| Gatilho do APScheduler | `scheduler.add_job(_run_detection_job, "interval", minutes=1, id="detection_rules_evaluation")` | "Interval" expressa diretamente a intenção do design ("roda a cada minuto"), ao contrário de "cron" (usado pelo job de retenção, que roda 1x/dia num horário fixo — intenção diferente). Mesma instância `scheduler` (`AsyncIOScheduler`) já criada na Fase 2; `AsyncIOScheduler` não paraleliza duas execuções do mesmo job por padrão (`max_instances=1`), o que já cobre o requisito do design de "o job nunca roda em paralelo consigo mesmo" sem nenhuma configuração extra. |
| Índice em `alerts` | `ix_alerts_tenant_rule_status` composto em `(tenant_id, rule_name, status)`, além do índice simples em `tenant_id` | É exatamente a consulta de deduplicação do job, repetida a cada 1 minuto por tenant ativo × regra fixa — não é um índice especulativo, é o hot-path da própria feature. |
| 404 em `PATCH /v1/alerts/{id}` cross-tenant | Filtro explícito `WHERE id = :id AND tenant_id = :tenant_id` na query, além da RLS | Defesa em profundidade — mesmo precedente já usado em `revoke_api_key` (`app/services/api_key_service.py`): nunca depender só da RLS, mesmo ela já garantindo o isolamento. |
| `seed.py::PERMISSIONS` | **Não** ganha `"alerts.manage"` nesta fase | Esse catálogo é vestigial: nenhum código lê `Permission.code` para autorizar (autorização real é 100% o dict hardcoded `ROLE_PERMISSIONS` em `app/core/rbac.py`). Desde que foi criado (Fase 1, um único commit), nenhuma fase posterior acrescentou um código novo ali — nem a Fase 2 (que reaproveitou `audit.read`). Mantém-se o padrão: só `rbac.py` muda. |

---

## Convenções gerais

- Todo comando é executado a partir da raiz do repositório `/home/user/lordam-cybershield`, salvo indicação contrária.
- Testes de backend: `cd backend && pytest <path> -v`. Testes de frontend: `cd frontend && npm test -- <path>`.
- Cada Task termina com commit próprio (`git commit`), nunca commitar segredos reais.
- Nenhuma Task desta fase implementa notificação externa (e-mail/Slack/webhook), regra configurável por tenant, correlação entre tipos de evento diferentes, granularidade por alvo específico (e-mail/IP), `auth.token_invalid` como gatilho, ou qualquer item de EDR/NDR/SOAR/IA/Active Defense/Cloud Security/Compliance Center/Portal/modelo comercial — YAGNI explícito do design (seção final).

---

## Milestone M1 — Tabela `alerts` (Postgres)

### Task 1: Modelo + migração `Alert` com RLS `FORCE`

**Files:**
- Create: `backend/app/models/alert.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/0017_alerts.py`
- Test: `backend/tests/integration/test_alert_model.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_alert_model.py
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_alert_roundtrip_and_isolation():
    tid_a, tid_b = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name in [(tid_a, "AlertA"), (tid_b, "AlertB")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        now = datetime.now(timezone.utc)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        session.add(Alert(
            tenant_id=tid_a, rule_name="auth.login_failed.burst", status="aberto",
            event_count=5, window_minutes=10, first_seen=now, last_seen=now,
        ))
        await session.commit()

        # tenant B nunca ve o alerta do tenant A, mesmo com uma query sem filtro de tenant_id.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_b)})
        rows = (await session.execute(select(Alert))).scalars().all()
        assert rows == []

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        rows = (await session.execute(select(Alert))).scalars().all()
        assert len(rows) == 1
        assert rows[0].rule_name == "auth.login_failed.burst"
        assert rows[0].status == "aberto"
        assert rows[0].event_count == 5
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_alert_model.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.models.alert'`

**Step 3: Write minimal implementation**
```python
# backend/app/models/alert.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPKMixin


class Alert(Base, UUIDPKMixin):
    __tablename__ = "alerts"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="aberto")
    event_count: Mapped[int] = mapped_column(Integer, nullable=False)
    window_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # server_default espelha o server_default=now() da migracao (0017): sem
    # ele aqui, o SQLAlchemy ORM envia NULL explicito para esta coluna
    # NOT NULL quando o caller nao define created_at manualmente (mesmo
    # motivo documentado em app/models/security_event.py).
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
```

`backend/app/models/__init__.py` (adicionar ao final):
```python
from app.models.alert import Alert  # noqa: F401
```

```python
# backend/alembic/versions/0017_alerts.py
#
# Fase 3 (deteccao/alertas sobre o SIEM): alertas gerados pelo job de
# avaliacao de regras de limiar (ver app/core/detection_rules.py e
# app/jobs/detection_job.py, Milestones seguintes). Mesmo padrao de RLS
# FORCE deny-by-default de toda tabela nova desde a Fase 1 (ver
# 0011_enable_rls.py e 0015_security_events.py).
#
# Nota: revision 0016 ja foi usada por um hotfix independente mesclado
# antes desta Task (lordam_retention_lookup, ver
# 0016_retention_lookup_role.py) -- esta migracao encadeia a partir dele.
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0017"
down_revision = "0016"


def upgrade():
    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_name", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="aberto"),
        sa.Column("event_count", sa.Integer, nullable=False),
        sa.Column("window_minutes", sa.Integer, nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index("ix_alerts_tenant_id", "alerts", ["tenant_id"])
    # Suporta a consulta de deduplicacao do job (Milestone M4): "ja existe
    # alerta aberto/reconhecido para esta regra+tenant?", repetida a cada
    # minuto por tenant ativo x regra fixa.
    op.create_index("ix_alerts_tenant_rule_status", "alerts", ["tenant_id", "rule_name", "status"])

    op.execute("ALTER TABLE alerts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE alerts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_alerts ON alerts
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    # Sem DELETE: alertas nao sao apagados nesta fase, so resolvidos (UPDATE).
    op.execute("GRANT SELECT, INSERT, UPDATE ON alerts TO lordam_app")


def downgrade():
    op.execute("DROP POLICY IF EXISTS tenant_isolation_alerts ON alerts")
    op.execute("ALTER TABLE alerts NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE alerts DISABLE ROW LEVEL SECURITY")
    op.drop_table("alerts")
```

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_alert_model.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: tabela alerts com RLS FORCE deny-by-default"`

---

## Milestone M2 — Descoberta de tenants ativos (bootstrap do job)

### Task 2: Role `lordam_tenant_lookup` + settings + engine dedicada

**Files:**
- Create: `backend/alembic/versions/0018_tenant_lookup_role.py`
- Modify: `backend/app/config.py`
- Modify: `backend/app/database.py`
- Modify: `.env.example`
- Test: `backend/tests/unit/test_config.py`

**Step 1: Write the failing test**
Adicionar ao final de `backend/tests/unit/test_config.py`:
```python
def test_settings_has_tenant_lookup_url_field(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    monkeypatch.setenv("DATABASE_URL_TENANT_LOOKUP", "postgresql+asyncpg://x:y@localhost/db")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url_tenant_lookup == "postgresql+asyncpg://x:y@localhost/db"
    finally:
        # Ver finally de test_settings_reads_env/test_settings_has_opensearch_defaults
        # acima: sem isso, o Settings cacheado com VAULT_MASTER_KEY="k"
        # (invalido) corrompe get_settings() para o resto do processo pytest.
        get_settings.cache_clear()
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_config.py::test_settings_has_tenant_lookup_url_field -v`
Expected: FAIL com `AttributeError: 'Settings' object has no attribute 'database_url_tenant_lookup'`

**Step 3: Write minimal implementation**
`backend/app/config.py` (adicionar à classe `Settings`, logo após `database_url_retention_lookup` -- campo acrescentado por um hotfix independente mesclado antes desta Task):
```python
    # Role minima e dedicada (lordam_tenant_lookup, Fase 3): usada SOMENTE
    # pelo job de deteccao para descobrir quais tenants estao ativos ANTES
    # de app.current_tenant_id estar setado (mesmo motivo de
    # database_url_login_lookup/database_url_api_key_lookup acima). Ver
    # alembic/versions/0018_tenant_lookup_role.py e app/database.py.
    database_url_tenant_lookup: str = ""
```

`backend/app/database.py` (adicionar logo após `AsyncSessionRetentionLookup` -- bloco acrescentado por um hotfix independente mesclado antes desta Task, ver nota da migração 0017 acima):
```python
# Conexao com a role minima e dedicada `lordam_tenant_lookup` (Fase 3, ver
# alembic/versions/0018_tenant_lookup_role.py). Mesmo motivo de
# engine_login_lookup/engine_api_key_lookup acima: o job de deteccao
# (app/jobs/detection_job.py) precisa descobrir quais tenants estao ativos
# ANTES de saber qual tenant_id setar em app.current_tenant_id -- e
# `tenants` tem FORCE ROW LEVEL SECURITY (0011). lordam_tenant_lookup tem
# BYPASSRLS mas so GRANT SELECT em (id, is_active) -- nada mais.
engine_tenant_lookup = create_async_engine(
    get_settings().database_url_tenant_lookup, poolclass=NullPool
)
AsyncSessionTenantLookup = async_sessionmaker(
    engine_tenant_lookup, expire_on_commit=False, class_=AsyncSession
)
```

`backend/alembic/versions/0018_tenant_lookup_role.py`:
```python
# backend/alembic/versions/0018_tenant_lookup_role.py
#
# Fase 3: o job de deteccao (app/jobs/detection_job.py) precisa descobrir
# QUAIS tenants estao ativos antes de poder setar app.current_tenant_id e
# avaliar as regras fixas para cada um -- mesmo problema de "ovo e galinha"
# ja resolvido para o lookup de usuario por e-mail (lordam_login_lookup,
# 0012), de ApiKey por hash (lordam_api_key_lookup, 0014) e de politicas de
# retencao (lordam_retention_lookup, 0016 -- hotfix independente mesclado
# antes desta Task): com FORCE ROW LEVEL SECURITY em `tenants`
# (0011_enable_rls.py), a role normal da aplicacao (lordam_app,
# NOBYPASSRLS) nao enxerga NENHUMA linha de `tenants` antes de
# app.current_tenant_id estar setado -- e sabe-lo exige, justamente, ja
# conhecer o tenant_id. Ver a Premissa "Descoberta de 'tenants ativos' pelo
# job" no cabecalho deste plano.
#
# Esta migracao cria a mesma solucao ja estabelecida para os outros tres
# casos: uma role dedicada e minima, `lordam_tenant_lookup`:
#   - NOSUPERUSER NOCREATEDB NOCREATEROLE: nenhum privilegio administrativo.
#   - BYPASSRLS: necessario pelo mesmo motivo de lordam_login_lookup/
#     lordam_api_key_lookup/lordam_retention_lookup.
#   - GRANT SELECT apenas nas colunas (id, is_active) de `tenants` --
#     `is_active` precisa estar no GRANT mesmo so aparecendo no WHERE da
#     consulta (list_active_tenant_ids, Task 3), pelo mesmo motivo
#     documentado em 0012 sobre a coluna `email`. Nenhum INSERT/UPDATE/
#     DELETE, nenhuma outra coluna, nenhuma outra tabela.
#
# Senha vem de POSTGRES_TENANT_LOOKUP_PASSWORD (variavel de ambiente),
# nunca hardcoded -- mesmo padrao de 0012/0014/0016. Fallback
# "change_me_in_env" mantido para nao quebrar CI/dev que ainda nao definem
# essa variavel.
import os

from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade():
    password = os.environ.get("POSTGRES_TENANT_LOOKUP_PASSWORD", "change_me_in_env")
    escaped_password = password.replace("'", "''")
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_tenant_lookup') THEN
                CREATE ROLE lordam_tenant_lookup LOGIN PASSWORD '{escaped_password}'
                    NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;
            END IF;
        END $$;
    """)
    op.execute("GRANT CONNECT ON DATABASE lordam TO lordam_tenant_lookup")
    op.execute("GRANT SELECT (id, is_active) ON tenants TO lordam_tenant_lookup")


def downgrade():
    op.execute("REVOKE SELECT (id, is_active) ON tenants FROM lordam_tenant_lookup")
    op.execute("REVOKE CONNECT ON DATABASE lordam FROM lordam_tenant_lookup")
    op.execute("DROP ROLE IF EXISTS lordam_tenant_lookup")
```

`.env.example` (adicionar ao final):
```
POSTGRES_TENANT_LOOKUP_PASSWORD=change_me_in_env
DATABASE_URL_TENANT_LOOKUP=postgresql+asyncpg://lordam_tenant_lookup:change_me_in_env@localhost:5432/lordam
```

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/unit/test_config.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: role minima lordam_tenant_lookup para descoberta de tenants ativos"`

---

### Task 3: `list_active_tenant_ids()` — serviço de descoberta

**Files:**
- Create: `backend/app/services/tenant_lookup_service.py`
- Test: `backend/tests/integration/test_tenant_lookup_service.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_tenant_lookup_service.py
import uuid

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_list_active_tenant_ids_excludes_inactive_tenants():
    from app.services.tenant_lookup_service import list_active_tenant_ids

    tid_active, tid_inactive = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name, active in [(tid_active, "LookupActive", True), (tid_inactive, "LookupInactive", False)]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}", is_active=active))
            await session.commit()

    ids = await list_active_tenant_ids()
    assert str(tid_active) in ids
    assert str(tid_inactive) not in ids
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_tenant_lookup_service.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.services.tenant_lookup_service'`

**Step 3: Write minimal implementation**
```python
# backend/app/services/tenant_lookup_service.py
#
# Fase 3: unico ponto de descoberta de tenants ativos, usado pelo job de
# deteccao (app/jobs/detection_job.py) para saber quais tenants avaliar
# ANTES de app.current_tenant_id estar setado -- ver Premissa no cabecalho
# do plano e alembic/versions/0018_tenant_lookup_role.py.
from sqlalchemy import select

from app.database import AsyncSessionTenantLookup
from app.models.tenant import Tenant


async def list_active_tenant_ids() -> list[str]:
    async with AsyncSessionTenantLookup() as session:
        rows = (await session.execute(
            select(Tenant.id).where(Tenant.is_active.is_(True))
        )).scalars().all()
    return [str(r) for r in rows]
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_tenant_lookup_service.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: list_active_tenant_ids via role dedicada lordam_tenant_lookup"`

---

## Milestone M3 — Regras fixas de detecção

### Task 4: `detection_rules.py`

**Files:**
- Create: `backend/app/core/detection_rules.py`
- Test: `backend/tests/unit/test_detection_rules.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_detection_rules.py
from app.core.detection_rules import DETECTION_RULES


def test_detection_rules_cover_login_mfa_and_api_key_bursts():
    names = {r.rule_name for r in DETECTION_RULES}
    assert names == {
        "auth.login_failed.burst",
        "auth.mfa_failed.burst",
        "auth.api_key_invalid.burst",
    }


def test_detection_rules_use_threshold_5_in_10_minutes():
    for rule in DETECTION_RULES:
        assert rule.threshold == 5
        assert rule.window_minutes == 10


def test_auth_token_invalid_has_no_rule():
    # auth.token_invalid e naturalmente ruidoso (tokens expiram o tempo
    # todo em uso normal) -- fora de escopo da v1 (YAGNI do design).
    assert not any(r.event_type == "auth.token_invalid" for r in DETECTION_RULES)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_detection_rules.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.core.detection_rules'`

**Step 3: Write minimal implementation**
```python
# backend/app/core/detection_rules.py
from dataclasses import dataclass


@dataclass(frozen=True)
class DetectionRule:
    rule_name: str
    event_type: str
    threshold: int
    window_minutes: int


# Lista fixa (hardcoded) de regras de limiar da v1 -- ver design da Fase 3,
# secao "Regras fixas". auth.token_invalid fica fora: e naturalmente
# ruidoso em uso normal, sem sinal real de ataque.
DETECTION_RULES: list[DetectionRule] = [
    DetectionRule(rule_name="auth.login_failed.burst", event_type="auth.login_failed", threshold=5, window_minutes=10),
    DetectionRule(rule_name="auth.mfa_failed.burst", event_type="auth.mfa_failed", threshold=5, window_minutes=10),
    DetectionRule(rule_name="auth.api_key_invalid.burst", event_type="auth.api_key_invalid", threshold=5, window_minutes=10),
]
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_detection_rules.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: regras fixas de deteccao por limiar"`

---

## Milestone M4 — Job de avaliação

### Task 5: `evaluate_rule_for_tenant` — cria alerta ao ultrapassar limiar

**Files:**
- Create: `backend/app/jobs/detection_job.py`
- Test: `backend/tests/integration/test_detection_job.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_detection_job.py
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.core.detection_rules import DetectionRule
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant

_RULE = DetectionRule(rule_name="auth.login_failed.burst", event_type="auth.login_failed", threshold=5, window_minutes=10)


async def _create_tenant(session, name="Det"):
    tid = uuid.uuid4()
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
    session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
    await session.commit()
    return tid


async def _insert_events(session, tenant_id, event_type, count):
    now = datetime.now(timezone.utc)
    for _ in range(count):
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, :e, :created_at)"
        ), {"t": tenant_id, "e": event_type, "created_at": now})
    await session.commit()


@pytest.mark.asyncio
async def test_creates_alert_when_threshold_is_exceeded():
    from app.jobs.detection_job import evaluate_rule_for_tenant

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det1")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert alert is not None
        assert alert.status == "aberto"
        assert alert.event_count == 5
        assert alert.rule_name == "auth.login_failed.burst"


@pytest.mark.asyncio
async def test_does_not_create_alert_below_threshold():
    from app.jobs.detection_job import evaluate_rule_for_tenant

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det2")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 4)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)

        assert alert is None
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.jobs.detection_job'`

**Step 3: Write minimal implementation**
```python
# backend/app/jobs/detection_job.py
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.detection_rules import DETECTION_RULES, DetectionRule
from app.models.alert import Alert

logger = logging.getLogger("lordam.detection")

_OPEN_STATUSES = ("aberto", "reconhecido")


async def evaluate_rule_for_tenant(session: AsyncSession, *, tenant_id: str, rule: DetectionRule) -> Alert | None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=rule.window_minutes)
    count = (await session.execute(
        text("SELECT count(*) FROM security_events WHERE tenant_id = :t AND event_type = :e AND created_at > :cutoff"),
        {"t": tenant_id, "e": rule.event_type, "cutoff": cutoff},
    )).scalar()

    if count < rule.threshold:
        return None

    alert = Alert(
        tenant_id=tenant_id, rule_name=rule.rule_name, status="aberto", event_count=count,
        window_minutes=rule.window_minutes, first_seen=datetime.now(timezone.utc), last_seen=datetime.now(timezone.utc),
    )
    session.add(alert)
    await session.flush()
    return alert
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: evaluate_rule_for_tenant cria alerta ao ultrapassar limiar"`

---

### Task 6: Deduplicação — não duplica enquanto aberto/reconhecido

**Files:**
- Modify: `backend/app/jobs/detection_job.py`
- Test: `backend/tests/integration/test_detection_job.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_detection_job.py`:
```python
@pytest.mark.asyncio
async def test_does_not_duplicate_alert_while_open():
    from sqlalchemy import select
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det3")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 2)  # total agora 7
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        second = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert second.id == first.id
        assert second.event_count == 7

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Alert).where(Alert.tenant_id == tid))).scalars().all()
        assert len(rows) == 1
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_detection_job.py::test_does_not_duplicate_alert_while_open -v`
Expected: FAIL (`second.id == first.id` falha -- cria um segundo alerta em vez de atualizar o existente)

**Step 3: Write minimal implementation**
`backend/app/jobs/detection_job.py` (substituir o corpo de `evaluate_rule_for_tenant` após o `if count < rule.threshold`):
```python
    now = datetime.now(timezone.utc)
    existing = (await session.execute(
        select(Alert).where(
            Alert.tenant_id == tenant_id,
            Alert.rule_name == rule.rule_name,
            Alert.status.in_(_OPEN_STATUSES),
        )
    )).scalars().first()
    if existing is not None:
        existing.event_count = count
        existing.last_seen = now
        await session.flush()
        return existing

    alert = Alert(
        tenant_id=tenant_id, rule_name=rule.rule_name, status="aberto", event_count=count,
        window_minutes=rule.window_minutes, first_seen=now, last_seen=now,
    )
    session.add(alert)
    await session.flush()
    return alert
```
(adicionar `select` ao import de `sqlalchemy` no topo do arquivo, junto de `text`.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: deduplicacao de alerta -- um por onda, sem duplicar enquanto aberto/reconhecido"`

---

### Task 7: Novo alerta após o anterior ser resolvido

**Files:**
- Test: `backend/tests/integration/test_detection_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_creates_new_alert_after_previous_is_resolved():
    from sqlalchemy import select
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det4")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first_row = (await session.execute(select(Alert).where(Alert.id == first.id))).scalar_one()
        first_row.status = "resolvido"
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        second = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert second.id != first.id
        assert second.status == "aberto"
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_detection_job.py::test_creates_new_alert_after_previous_is_resolved -v`
Expected: Na verdade este teste já deve passar com a implementação da Task 6 (`.status.in_(_OPEN_STATUSES)` já exclui `"resolvido"` da busca) — rode para **confirmar** que passa, sem alterar código nesta Task. Se falhar, revise a Task 6.

**Step 3: Write minimal implementation**
N/A — comportamento já coberto pela Task 6. Esta Task existe só para registrar o teste de aceite explícito pedido pelo design ("cria um novo alerta depois que o anterior foi resolvido").

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: cobre criacao de novo alerta apos resolucao do anterior"`

---

### Task 8: `run_detection_for_tenant` — avalia as 3 regras fixas para um tenant

**Files:**
- Modify: `backend/app/jobs/detection_job.py`
- Test: `backend/tests/integration/test_detection_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_run_detection_for_tenant_evaluates_all_fixed_rules():
    from sqlalchemy import select
    from app.jobs.detection_job import run_detection_for_tenant
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "Det5")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await _insert_events(session, str(tid), "auth.mfa_failed", 5)
        await _insert_events(session, str(tid), "auth.api_key_invalid", 2)  # abaixo do limiar

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await run_detection_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Alert).where(Alert.tenant_id == tid))).scalars().all()
        rule_names = {r.rule_name for r in rows}
        assert rule_names == {"auth.login_failed.burst", "auth.mfa_failed.burst"}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_detection_job.py::test_run_detection_for_tenant_evaluates_all_fixed_rules -v`
Expected: FAIL com `ImportError: cannot import name 'run_detection_for_tenant'`

**Step 3: Write minimal implementation**
Adicionar ao final de `backend/app/jobs/detection_job.py`:
```python
async def run_detection_for_tenant(session: AsyncSession, *, tenant_id: str) -> None:
    for rule in DETECTION_RULES:
        await evaluate_rule_for_tenant(session, tenant_id=tenant_id, rule=rule)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: run_detection_for_tenant avalia as 3 regras fixas de uma vez"`

---

### Task 9: `run_detection_for_all_tenants` — descoberta real de tenants + resiliência

**Files:**
- Modify: `backend/app/jobs/detection_job.py`
- Test: `backend/tests/integration/test_detection_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_run_detection_for_all_tenants_creates_alerts_for_active_tenants_only():
    from sqlalchemy import select
    from app.jobs.detection_job import run_detection_for_all_tenants
    from app.models.alert import Alert

    async with AsyncSessionLocal() as session:
        tid_active, tid_inactive = uuid.uuid4(), uuid.uuid4()
        for tid, name, active in [(tid_active, "DetAllA", True), (tid_inactive, "DetAllB", False)]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}", is_active=active))
            await session.commit()

        for tid in (tid_active, tid_inactive):
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            await _insert_events(session, str(tid), "auth.login_failed", 5)

    async with AsyncSessionLocal() as session:
        await run_detection_for_all_tenants(session)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_active)})
        active_alerts = (await session.execute(select(Alert).where(Alert.tenant_id == tid_active))).scalars().all()
        assert len(active_alerts) == 1

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_inactive)})
        inactive_alerts = (await session.execute(select(Alert).where(Alert.tenant_id == tid_inactive))).scalars().all()
        assert len(inactive_alerts) == 0


@pytest.mark.asyncio
async def test_run_detection_for_all_tenants_continues_after_one_tenant_fails(monkeypatch):
    import app.jobs.detection_job as mod

    async with AsyncSessionLocal() as session:
        tid_fail, tid_ok = uuid.uuid4(), uuid.uuid4()
        for tid, name in [(tid_fail, "DetFail"), (tid_ok, "DetOk")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        for tid in (tid_fail, tid_ok):
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            await _insert_events(session, str(tid), "auth.login_failed", 5)

    original = mod.run_detection_for_tenant

    async def _boom(session, *, tenant_id):
        if tenant_id == str(tid_fail):
            raise RuntimeError("falha simulada")
        return await original(session, tenant_id=tenant_id)

    monkeypatch.setattr(mod, "run_detection_for_tenant", _boom)

    async with AsyncSessionLocal() as session:
        await mod.run_detection_for_all_tenants(session)

        from sqlalchemy import select
        from app.models.alert import Alert

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_ok)})
        ok_alerts = (await session.execute(select(Alert).where(Alert.tenant_id == tid_ok))).scalars().all()
        assert len(ok_alerts) == 1
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_detection_job.py -k run_detection_for_all_tenants -v`
Expected: FAIL com `ImportError: cannot import name 'run_detection_for_all_tenants'`

**Step 3: Write minimal implementation**
Adicionar ao final de `backend/app/jobs/detection_job.py` (e ajustar o import do topo para incluir `list_active_tenant_ids`):
```python
from app.services.tenant_lookup_service import list_active_tenant_ids


async def run_detection_for_all_tenants(session: AsyncSession) -> int:
    processed = 0
    for tenant_id in await list_active_tenant_ids():
        try:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
            await run_detection_for_tenant(session, tenant_id=tenant_id)
            await session.commit()
            processed += 1
        except Exception:
            logger.exception("falha ao avaliar regras de deteccao para tenant %s", tenant_id)
            await session.rollback()
    return processed
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: run_detection_for_all_tenants descobre tenants ativos e e resiliente por tenant"`

---

### Task 10: Agendamento no scheduler (a cada 1 minuto)

**Files:**
- Modify: `backend/app/jobs/scheduler.py`
- Test: `backend/tests/unit/test_detection_scheduler.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_detection_scheduler.py
from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_detection_job():
    start_scheduler()
    try:
        job = scheduler.get_job("detection_rules_evaluation")
        assert job is not None
    finally:
        scheduler.shutdown(wait=False)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_detection_scheduler.py -v`
Expected: FAIL (`job is None` -- job ainda não registrado)

**Step 3: Write minimal implementation**
```python
# backend/app/jobs/scheduler.py
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import AsyncSessionLocal
from app.jobs.detection_job import run_detection_for_all_tenants
from app.jobs.retention_job import run_retention_for_all_tenants

scheduler = AsyncIOScheduler()


async def _run_retention_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_retention_for_all_tenants(session)


async def _run_detection_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_detection_for_all_tenants(session)


def start_scheduler() -> None:
    if not scheduler.get_job("security_events_retention"):
        scheduler.add_job(_run_retention_job, "cron", hour=4, id="security_events_retention")
    if not scheduler.get_job("detection_rules_evaluation"):
        scheduler.add_job(_run_detection_job, "interval", minutes=1, id="detection_rules_evaluation")
    if not scheduler.running:
        scheduler.start()
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_detection_scheduler.py tests/unit/test_retention_scheduler.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: agenda job de deteccao a cada 1 minuto no scheduler existente"`

---

## Milestone M5 — RBAC

### Task 11: Permissão `alerts.manage` (administrador + analista)

**Files:**
- Modify: `backend/app/core/rbac.py`
- Test: `backend/tests/unit/test_rbac_alerts_permission.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_rbac_alerts_permission.py
from app.core.rbac import ROLE_PERMISSIONS


def test_administrador_and_analista_have_alerts_manage():
    assert "alerts.manage" in ROLE_PERMISSIONS["administrador"]
    assert "alerts.manage" in ROLE_PERMISSIONS["analista"]


def test_cliente_does_not_have_alerts_manage():
    assert "alerts.manage" not in ROLE_PERMISSIONS["cliente"]
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_rbac_alerts_permission.py -v`
Expected: FAIL (`"alerts.manage" in ROLE_PERMISSIONS["administrador"]` é `False`)

**Step 3: Write minimal implementation**
```python
# backend/app/core/rbac.py
from fastapi import HTTPException

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "administrador": {"tenants.manage", "users.manage", "audit.read", "apikeys.manage", "health.read", "health.write", "alerts.manage"},
    "analista": {"audit.read", "health.read", "health.write", "alerts.manage"},
    "cliente": set(),
}

def require_permission(code: str):
    def _dependency(current_user: dict) -> dict:
        role = current_user.get("role")
        if code not in ROLE_PERMISSIONS.get(role, set()):
            raise HTTPException(status_code=403, detail="permissao negada")
        return current_user
    return _dependency
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_rbac_alerts_permission.py tests/unit/test_rbac_dependency.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: permissao alerts.manage para administrador e analista"`

---

## Milestone M6 — API

### Task 12: Schemas `AlertOut` / `AlertsResponse` / `AlertUpdate`

**Files:**
- Create: `backend/app/schemas/alert.py`
- Test: `backend/tests/unit/test_alert_schemas.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_alert_schemas.py
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.alert import AlertOut, AlertsResponse, AlertUpdate


def test_alert_update_accepts_reconhecido_and_resolvido():
    assert AlertUpdate(status="reconhecido").status == "reconhecido"
    assert AlertUpdate(status="resolvido").status == "resolvido"


def test_alert_update_rejects_aberto():
    # Ciclo de vida do design: aberto -> reconhecido/resolvido. So o job de
    # deteccao atribui "aberto" (na criacao) -- nunca a API.
    with pytest.raises(ValidationError):
        AlertUpdate(status="aberto")


def test_alert_out_and_alerts_response_roundtrip():
    now = datetime.now(timezone.utc)
    alert = AlertOut(
        id="1", rule_name="auth.login_failed.burst", status="aberto", event_count=5,
        window_minutes=10, first_seen=now, last_seen=now, created_at=now,
        resolved_at=None, resolved_by=None,
    )
    response = AlertsResponse(items=[alert], total=1)
    assert response.total == 1
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_alert_schemas.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.schemas.alert'`

**Step 3: Write minimal implementation**
```python
# backend/app/schemas/alert.py
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class AlertOut(BaseModel):
    id: str
    rule_name: str
    status: str
    event_count: int
    window_minutes: int
    first_seen: datetime
    last_seen: datetime
    created_at: datetime
    resolved_at: datetime | None = None
    resolved_by: str | None = None


class AlertsResponse(BaseModel):
    items: list[AlertOut]
    total: int


class AlertUpdate(BaseModel):
    # So reconhecido/resolvido sao transicoes validas via API -- "aberto" e
    # so o estado inicial, atribuido pelo job de deteccao.
    status: Literal["reconhecido", "resolvido"]
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_alert_schemas.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: schemas de Alert com ciclo de vida restrito via Literal"`

---

### Task 13: `GET /v1/alerts` — protegida por `audit.read`

**Files:**
- Create: `backend/app/api/v1/alerts.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_alerts_endpoint.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_alerts_endpoint.py
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert


async def _insert_alert(tenant_id, *, rule_name="auth.login_failed.burst", status="aberto", event_count=5):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name=rule_name, status=status,
                      event_count=event_count, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.commit()
        return str(alert.id)


def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/alerts")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_sees_own_tenant_alerts(client_tenant_a, tenant_a):
    await _insert_alert(tenant_a.id)

    resp = client_tenant_a.get("/v1/alerts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert any(a["rule_name"] == "auth.login_failed.burst" for a in body["items"])


@pytest.mark.asyncio
async def test_analista_can_also_list_alerts(client_tenant_a_as_analista, tenant_a):
    await _insert_alert(tenant_a.id)
    resp = client_tenant_a_as_analista.get("/v1/alerts")
    assert resp.status_code == 200
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -v`
Expected: FAIL com `404 Not Found` (rota `/v1/alerts` ainda não existe)

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/alerts.py
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.database import get_db
from app.models.alert import Alert
from app.schemas.alert import AlertOut, AlertsResponse

router = APIRouter(prefix="/v1/alerts", tags=["alerts"])


def _to_out(a: Alert) -> AlertOut:
    return AlertOut(
        id=str(a.id), rule_name=a.rule_name, status=a.status, event_count=a.event_count,
        window_minutes=a.window_minutes, first_seen=a.first_seen, last_seen=a.last_seen,
        created_at=a.created_at, resolved_at=a.resolved_at,
        resolved_by=str(a.resolved_by) if a.resolved_by else None,
    )


@router.get("", response_model=AlertsResponse)
async def list_alerts(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    rows = (await db.execute(select(Alert).order_by(Alert.last_seen.desc()))).scalars().all()  # RLS restringe ao tenant da sessao
    return AlertsResponse(items=[_to_out(a) for a in rows], total=len(rows))
```

`backend/app/main.py` (adicionar import e `include_router`, logo após `siem_router`):
```python
from app.api.v1.alerts import router as alerts_router
...
app.include_router(alerts_router)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: GET /v1/alerts protegida por audit.read"`

---

### Task 14: `PATCH /v1/alerts/{id}` — protegida por `alerts.manage`, 404 cross-tenant

**Files:**
- Modify: `backend/app/api/v1/alerts.py`
- Test: `backend/tests/integration/test_alerts_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_alerts_endpoint.py`:
```python
@pytest.mark.asyncio
async def test_administrador_can_acknowledge_and_resolve_own_tenant_alert(client_tenant_a, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)

    ack_resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "reconhecido"

    resolve_resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "resolvido"})
    assert resolve_resp.status_code == 200
    body = resolve_resp.json()
    assert body["status"] == "resolvido"
    assert body["resolved_at"] is not None
    assert body["resolved_by"] is not None


@pytest.mark.asyncio
async def test_analista_can_also_update_alert_status(client_tenant_a_as_analista, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    resp = client_tenant_a_as_analista.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_cliente_cannot_update_alert_status(client_tenant_a_as_cliente, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    resp = client_tenant_a_as_cliente.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_updating_another_tenants_alert_returns_404_not_403(client_tenant_a, client_tenant_b, tenant_b):
    alert_id = await _insert_alert(tenant_b.id)
    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 404
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -k update_alert_status -v`
Expected: FAIL com `405 Method Not Allowed` (rota `PATCH /v1/alerts/{id}` ainda não existe)

**Step 3: Write minimal implementation**
Adicionar a `backend/app/api/v1/alerts.py` (ajustar imports do topo para incluir `HTTPException`, `datetime`/`timezone` e `AlertUpdate`):
```python
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
...
from app.schemas.alert import AlertOut, AlertsResponse, AlertUpdate
...


@router.patch("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: str, payload: AlertUpdate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    require_permission("alerts.manage")(user)
    # Filtro explicito por id E tenant_id, alem da RLS -- mesmo padrao de
    # defesa em profundidade de revoke_api_key (app/services/api_key_service.py):
    # um id de alerta de OUTRO tenant retorna 404, nunca 403, para nao
    # revelar sua existencia.
    alert = (await db.execute(
        select(Alert).where(Alert.id == alert_id, Alert.tenant_id == user["tenant_id"])
    )).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="alerta nao encontrado")

    alert.status = payload.status
    if payload.status == "resolvido":
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by = user["user_id"]
    await db.flush()
    return _to_out(alert)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: PATCH /v1/alerts/{id} protegida por alerts.manage, 404 cross-tenant"`

---

## Milestone M7 — Isolamento multi-tenant (bloqueante)

### Task 15: RLS deny-by-default em `alerts`

**Files:**
- Test: `backend/tests/isolation/test_alerts_rls_deny_by_default.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_alerts_rls_deny_by_default.py
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_no_alerts_visible_without_tenant_context():
    tid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="AlertRls", slug=f"alertrls-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Alert(tenant_id=tid, rule_name="auth.login_failed.burst", status="aberto",
                           event_count=5, window_minutes=10, first_seen=now, last_seen=now))
        await session.commit()

    async with AsyncSessionLocal() as session:
        # Nenhum set_config nesta sessao nova.
        result = await session.execute(text("SELECT count(*) FROM alerts"))
        assert result.scalar() == 0


@pytest.mark.asyncio
async def test_app_role_cannot_disable_rls_on_alerts():
    async with AsyncSessionLocal() as session:
        with pytest.raises(Exception):
            await session.execute(text("ALTER TABLE alerts DISABLE ROW LEVEL SECURITY"))
```

Este teste já passa assim que a Task 1 (migração `0017`) estiver aplicada — esta Task existe para registrar o requisito explícito do design ("Isolamento... bloqueante... RLS deny-by-default na tabela `alerts` testado com o mesmo padrão de 'SELECT sem filtro de aplicação retorna vazio' das fases anteriores") como teste próprio e nomeado.

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_alerts_rls_deny_by_default.py -v`
Expected: Se a Task 1 já foi aplicada, este teste já passa (nada a corrigir); rode mesmo assim para confirmar.

**Step 3: Write minimal implementation**
N/A — comportamento já garantido pela migração `0017` (Task 1).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_alerts_rls_deny_by_default.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento bloqueante -- RLS deny-by-default em alerts"`

---

### Task 16: Isolamento via API — tenant A nunca vê/edita alerta de tenant B

**Files:**
- Test: `backend/tests/isolation/test_alerts_cross_tenant.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_alerts_cross_tenant.py
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert


async def _insert_alert(tenant_id):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status="aberto",
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.commit()
        return str(alert.id)


@pytest.mark.asyncio
async def test_tenant_a_never_sees_tenant_b_alerts(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    await _insert_alert(tenant_a.id)
    await _insert_alert(tenant_b.id)

    ids_a = [a["id"] for a in client_tenant_a.get("/v1/alerts").json()["items"]]
    ids_b = [a["id"] for a in client_tenant_b.get("/v1/alerts").json()["items"]]

    assert set(ids_a).isdisjoint(set(ids_b))


@pytest.mark.asyncio
async def test_tenant_a_cannot_acknowledge_tenant_bs_alert(client_tenant_a, tenant_b):
    alert_id = await _insert_alert(tenant_b.id)
    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 404
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_alerts_cross_tenant.py -v`
Expected: Se as Tasks 13/14 já foram aplicadas, este teste já passa; rode mesmo assim para confirmar (é a suíte bloqueante de isolamento, deve rodar verde antes de qualquer merge).

**Step 3: Write minimal implementation**
N/A — comportamento já garantido pelas Tasks 13/14 (RLS + filtro explícito por tenant_id).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_alerts_cross_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento bloqueante -- GET/PATCH /v1/alerts nunca vazam entre tenants"`

---

## Milestone M8 — CI

### Task 17: `DATABASE_URL_TENANT_LOOKUP` nos jobs `test` e `isolation`

**Files:**
- Modify: `.github/workflows/ci.yml`

**Step 1: Write the failing test**
N/A — mudança de infraestrutura de CI, verificada rodando a suíte completa localmente com as mesmas variáveis que o CI usa (Step 2).

**Step 2: Run test to verify it fails**
Run (simulando o ambiente do CI localmente):
```
cd backend && unset DATABASE_URL_TENANT_LOOKUP && pytest tests/unit tests/integration -v
```
Expected: FAIL na coleta dos testes (`ArgumentError` / `ValidationError` de URL vazia) assim que qualquer teste importa `app.database` — mesmo sintoma já documentado nos comentários do job `test` do `ci.yml` para `DATABASE_URL_LOGIN_LOOKUP`/`DATABASE_URL_API_KEY_LOOKUP`, porque `engine_tenant_lookup` (Task 2) é instanciada eagerly no import do módulo.

**Step 3: Write minimal implementation**
`.github/workflows/ci.yml`: no job `test` (dentro do bloco `env:`, logo após a linha de `DATABASE_URL_API_KEY_LOOKUP`):
```yaml
      # Role minima e dedicada lordam_tenant_lookup (Fase 3, ver
      # backend/alembic/versions/0018_tenant_lookup_role.py e
      # backend/app/config.py::database_url_tenant_lookup) -- mesmo motivo
      # de DATABASE_URL_LOGIN_LOOKUP/DATABASE_URL_API_KEY_LOOKUP acima.
      DATABASE_URL_TENANT_LOOKUP: postgresql+asyncpg://lordam_tenant_lookup:change_me_in_env@localhost:5432/lordam
```
E a mesma linha (com o mesmo comentário, adaptado) no job `isolation`, logo após `DATABASE_URL_API_KEY_LOOKUP` daquele bloco.

**Step 4: Run test to verify it passes**
Run:
```
cd backend && export DATABASE_URL_TENANT_LOOKUP=postgresql+asyncpg://lordam_tenant_lookup:change_me_in_env@localhost:5432/lordam && pytest tests/unit tests/integration tests/isolation -v
```
Expected: PASS

**Step 5: Commit**
`git commit -m "ci: adiciona DATABASE_URL_TENANT_LOOKUP aos jobs test e isolation"`

---

## Milestone M9 — Frontend: página `/alertas`

### Task 18: Rota proxy `GET /api/alerts`

**Files:**
- Create: `frontend/app/api/alerts/route.ts`
- Test: `frontend/app/api/alerts/route.test.ts`

**Step 1: Write the failing test**
```typescript
// frontend/app/api/alerts/route.test.ts
import { NextRequest } from "next/server";
import { GET } from "./route";

test("forwards Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items: [], total: 0 }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/alerts", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [, calledInit] = fetchMock.mock.calls[0];
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/alerts");
  const res = await GET(req);
  expect(res.status).toBe(401);
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- app/api/alerts/route.test.ts`
Expected: FAIL (módulo `./route` não existe)

**Step 3: Write minimal implementation**
```typescript
// frontend/app/api/alerts/route.ts — proxy server-side: le o cookie
// httpOnly "lordam_session" e repassa como Authorization Bearer; o token
// nunca chega ao JavaScript do navegador (mesmo cuidado de
// frontend/app/api/siem/events/route.ts).
import { NextRequest, NextResponse } from "next/server";

export async function GET(req: NextRequest) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/alerts`;
  const res = await fetch(backendUrl, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- app/api/alerts/route.test.ts`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: rota proxy GET /api/alerts"`

---

### Task 19: Rota proxy `PATCH /api/alerts/[id]`

**Files:**
- Create: `frontend/app/api/alerts/[id]/route.ts`
- Test: `frontend/app/api/alerts/[id]/route.test.ts`

**Step 1: Write the failing test**
```typescript
// frontend/app/api/alerts/[id]/route.test.ts
import { NextRequest } from "next/server";
import { PATCH } from "./route";

test("forwards status payload and Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ id: "1", status: "reconhecido" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/alerts/1", {
    method: "PATCH",
    headers: { cookie: "lordam_session=token-abc" },
    body: JSON.stringify({ status: "reconhecido" }),
  });
  const res = await PATCH(req, { params: Promise.resolve({ id: "1" }) });

  expect(res.status).toBe(200);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("/v1/alerts/1");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
  expect(JSON.parse(calledInit.body)).toEqual({ status: "reconhecido" });

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/alerts/1", {
    method: "PATCH",
    body: JSON.stringify({ status: "reconhecido" }),
  });
  const res = await PATCH(req, { params: Promise.resolve({ id: "1" }) });
  expect(res.status).toBe(401);
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/api/alerts/[id]/route.test.ts"`
Expected: FAIL (módulo `./route` não existe)

**Step 3: Write minimal implementation**
```typescript
// frontend/app/api/alerts/[id]/route.ts — mesmo padrao de proxy de
// frontend/app/api/alerts/route.ts, para PATCH /v1/alerts/{id}.
import { NextRequest, NextResponse } from "next/server";

export async function PATCH(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const { id } = await params;
  const payload = await req.json();
  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/alerts/${id}`;
  const res = await fetch(backendUrl, {
    method: "PATCH",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/api/alerts/[id]/route.test.ts"`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: rota proxy PATCH /api/alerts/[id]"`

---

### Task 20: Página `/alertas` — lista + reconhecer/resolver

**Files:**
- Create: `frontend/app/alertas/page.tsx`
- Test: `frontend/app/alertas/page.test.tsx`

**Step 1: Write the failing test**
```tsx
// frontend/app/alertas/page.test.tsx
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import AlertasPage from "./page";

function mockFetchSequence(responses: Array<{ ok: boolean; status: number; json: () => Promise<unknown> }>) {
  const fetchMock = vi.fn();
  responses.forEach((r) => fetchMock.mockResolvedValueOnce(r));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads and renders alerts on mount", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => ({
        items: [
          { id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
            window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z",
            resolved_at: null },
        ],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/auth\.login_failed\.burst/i)).toBeInTheDocument());
  expect(screen.getByText(/^aberto$/i)).toBeInTheDocument();
});

test("shows an empty-state message when there are no alerts", async () => {
  mockFetchSequence([{ ok: true, status: 200, json: async () => ({ items: [], total: 0 }) }]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/nenhum alerta/i)).toBeInTheDocument());
});

test("shows a generic error message when loading fails", async () => {
  mockFetchSequence([{ ok: false, status: 500, json: async () => ({}) }]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/n[ãa]o foi poss[íi]vel/i));
});

test("acknowledging an open alert calls PATCH and reloads the list", async () => {
  const fetchMock = mockFetchSequence([
    {
      ok: true, status: 200,
      json: async () => ({
        items: [{ id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
          window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z", resolved_at: null }],
        total: 1,
      }),
    },
    { ok: true, status: 200, json: async () => ({ id: "1", status: "reconhecido" }) },
    {
      ok: true, status: 200,
      json: async () => ({
        items: [{ id: "1", rule_name: "auth.login_failed.burst", status: "reconhecido", event_count: 5,
          window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z", resolved_at: null }],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByRole("button", { name: /reconhecer/i })).toBeInTheDocument());

  fireEvent.click(screen.getByRole("button", { name: /reconhecer/i }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  const [patchUrl, patchInit] = fetchMock.mock.calls[1];
  expect(patchUrl).toBe("/api/alerts/1");
  expect(patchInit.method).toBe("PATCH");
  expect(JSON.parse(patchInit.body)).toEqual({ status: "reconhecido" });
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- app/alertas/page.test.tsx`
Expected: FAIL (módulo `./page` não existe)

**Step 3: Write minimal implementation**
```tsx
// frontend/app/alertas/page.tsx
"use client";
import { useEffect, useState } from "react";

type AlertItem = {
  id: string;
  rule_name: string;
  status: string;
  event_count: number;
  window_minutes: number;
  first_seen: string;
  last_seen: string;
  resolved_at: string | null;
};

type AlertsResponse = {
  items: AlertItem[];
  total: number;
};

const STATUS_LABEL: Record<string, string> = {
  aberto: "Aberto",
  reconhecido: "Reconhecido",
  resolvido: "Resolvido",
};

function statusBadgeClass(status: string) {
  if (status === "aberto") return "bg-danger-50 text-danger-700";
  if (status === "reconhecido") return "bg-accent-50 text-accent-700";
  return "bg-surface-muted text-ink-600";
}

export default function AlertasPage() {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  async function loadAlerts() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/alerts");
      if (!res.ok) {
        setError("Não foi possível carregar os alertas. Tente novamente.");
        setAlerts([]);
        return;
      }
      const body: AlertsResponse = await res.json();
      setAlerts(body.items ?? []);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAlerts();
  }, []);

  async function updateStatus(id: string, status: "reconhecido" | "resolvido") {
    setUpdatingId(id);
    try {
      const res = await fetch(`/api/alerts/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!res.ok) {
        setError("Não foi possível atualizar o alerta. Tente novamente.");
        return;
      }
      await loadAlerts();
    } finally {
      setUpdatingId(null);
    }
  }

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">Alertas</h1>
        <p className="mt-1 text-sm text-ink-600">
          Alertas gerados pelas regras de detecção sobre os eventos de segurança do tenant.
        </p>
      </header>

      {error && (
        <p role="alert" className="rounded-md border border-danger-100 bg-danger-50 px-4 py-3 text-sm text-danger-700">
          {error}
        </p>
      )}

      {!error && (
        <div className="overflow-hidden rounded-lg border border-surface-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-surface-border bg-surface-muted text-xs uppercase tracking-wide text-ink-600">
                <th className="px-4 py-3 font-medium">Regra</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Eventos</th>
                <th className="px-4 py-3 font-medium">Última ocorrência</th>
                <th className="px-4 py-3 font-medium">Ações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-border">
              {loading && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-sm text-ink-500">
                    Carregando alertas...
                  </td>
                </tr>
              )}

              {!loading && alerts.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-sm text-ink-500">
                    Nenhum alerta no momento.
                  </td>
                </tr>
              )}

              {!loading &&
                alerts.map((alert) => (
                  <tr key={alert.id} className="hover:bg-surface-muted/60">
                    <td className="px-4 py-3 font-medium text-ink-900">{alert.rule_name}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${statusBadgeClass(alert.status)}`}>
                        {STATUS_LABEL[alert.status] ?? alert.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-ink-700">{alert.event_count}</td>
                    <td className="px-4 py-3 text-ink-700">
                      {new Date(alert.last_seen).toLocaleString("pt-BR")}
                    </td>
                    <td className="px-4 py-3">
                      {alert.status !== "resolvido" && (
                        <div className="flex gap-2">
                          {alert.status === "aberto" && (
                            <button
                              type="button"
                              disabled={updatingId === alert.id}
                              onClick={() => updateStatus(alert.id, "reconhecido")}
                              className="rounded-md border border-surface-border bg-surface px-3 py-1.5 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              Reconhecer
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={updatingId === alert.id}
                            onClick={() => updateStatus(alert.id, "resolvido")}
                            className="rounded-md bg-accent-600 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-accent-700 disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            Resolver
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- app/alertas/page.test.tsx`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: pagina /alertas com lista, reconhecer e resolver"`

---

### Task 21: Link de navegação `/alertas` no layout do dashboard

**Files:**
- Modify: `frontend/app/(dashboard)/layout.tsx`
- Modify: `frontend/app/(dashboard)/layout.test.tsx`

**Step 1: Write the failing test**
Adicionar a `frontend/app/(dashboard)/layout.test.tsx`:
```typescript
test("shows Alertas link for analista role but not for cliente", () => {
  const { rerender } = render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.queryByText(/^alertas$/i)).not.toBeInTheDocument();

  rerender(<DashboardLayout role="analista">{null}</DashboardLayout>);
  expect(screen.getByText(/^alertas$/i)).toBeInTheDocument();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/(dashboard)/layout.test.tsx"`
Expected: FAIL (link `/alertas` ainda não existe)

**Step 3: Write minimal implementation**
`frontend/app/(dashboard)/layout.tsx` (adicionar logo após o bloco do link `/siem`, mesma condição de papel):
```tsx
          {(role === "administrador" || role === "analista") && (
            <a
              href="/alertas"
              className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Alertas
            </a>
          )}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/(dashboard)/layout.test.tsx"`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: link de navegacao para /alertas no dashboard"`

---

## Milestone M10 — Checklist final de rastreabilidade

### Task 22: Checklist final contra o design da Fase 3

**Files:**
- Modify: `docs/plans/2026-12-29-fase3-deteccao-design.md` (seção final, só anexar)

**Step 1-4: N/A** (checklist documental, não há código a testar).

**Step 3: Write minimal implementation**
Anexar ao final do design uma seção curta confirmando, item a item, que cada ponto das seções "Componentes", "Fluxo de dados" e "Testes" do design tem uma Task correspondente nesta implementação (Tasks 1-21 acima), que a Premissa sobre a role `lordam_tenant_lookup` (não prevista literalmente no design) está documentada e justificada, e que nenhum item do "YAGNI — fora de escopo" foi implementado.

**Step 5: Commit**
`git commit -m "docs: checklist de rastreabilidade fase 3 deteccao/alertas"`
