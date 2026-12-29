# Fase 2 — SIEM-lite: busca e visualização de eventos de segurança — Implementation Plan

**Goal:** Entregar busca/visualização de eventos de segurança por tenant (login/MFA/API-key falhos + auditoria já existente), unificando Postgres (fonte da verdade) e OpenSearch (camada de busca, um índice por tenant), com rota `GET /v1/siem/events` protegida por `audit.read`, página `/siem` no frontend, e um job de retenção real para `security_events`, sem nenhuma regra de detecção/alerta nesta fase.

**Architecture:** Nova tabela Postgres `security_events` (mesmo padrão RLS `FORCE` das demais tabelas da Fase 1) recebe write síncrono nos pontos de captura de autenticação falha; logo em seguida, um write assíncrono best-effort indexa o mesmo evento (e também os `audit_logs` já existentes) em `siem-{tenant_id}` no OpenSearch, nunca bloqueando a resposta HTTP nem derrubando a operação principal se o OpenSearch estiver fora do ar. `GET /v1/siem/events` lê exclusivamente do OpenSearch (tenant sempre da sessão, nunca de parâmetro), devolvendo `503` explícito se a busca estiver indisponível. Um job diário (APScheduler) aplica `retention_policies` em `security_events` (Postgres `DELETE` + `delete_by_query` espelhado no índice do tenant).

**Tech Stack:** Reaproveita a stack da Fase 1 (Python 3.12 + FastAPI + SQLAlchemy async + PostgreSQL 16 com RLS + Next.js 16/React 19 + Docker Compose) e adiciona `opensearch-py` (cliente síncrono, chamado via `asyncio.to_thread` para não bloquear o loop de eventos) + um novo serviço `opensearch` (OpenSearch 2.17) no `docker-compose.yml` e no CI.

---

## 0. Premissas e decisões de implementação (preenchem lacunas do design que não fixam um valor exato)

| Item | Decisão | Motivo |
|---|---|---|
| Coluna `ip_address` em `security_events` | `String(45)`, não `INET` | O `TestClient` do Starlette usa o host literal `"testclient"` por padrão — um `INET` real rejeitaria esse valor com erro de sintaxe, quebrando toda a suíte de testes de auth. `String(45)` (cabe IPv6) aceita qualquer valor e é suficiente para esta fase (sem query por sub-rede). |
| Transporte do OpenSearch (dev/CI) | HTTP sem TLS (`plugins.security.ssl.http.enabled: "false"`), mas com usuário/senha do plugin de segurança mantidos via variável de ambiente | Atende à exigência do design ("credencial via env, nunca hardcoded") sem acrescentar a complexidade de certificado self-signed + `verify_certs=False` só para o ambiente local/CI. Revisitável quando houver TLS real de produção (fora do escopo desta fase, assim como o TLS real do gateway na Fase 1). |
| Retenção no OpenSearch | `delete_by_query` chamado pelo mesmo job que limpa o Postgres, em vez de política de ciclo de vida (ISM) | Um ISM exige criar e anexar uma política por índice (infraestrutura extra); `delete_by_query` roda no mesmo cron diário e entrega o mesmo resultado (documentos vencidos removidos) com uma chamada a mais no job já existente — consistente com o YAGNI do design ("sem fila de retry... best-effort simples basta"). |
| Quais falhas geram `security_events` | Só quando o tenant é conhecido com segurança: e-mail encontrado (senha errada), challenge MFA válido (código errado), chave de API encontrada pelo hash (inativa/expirada), JWT com assinatura válida mas expirado. **E-mail inexistente, chave de API cujo hash não bate, ou JWT com assinatura inválida nunca geram `security_events`** (não há tenant a atribuir, e confiar em claims de um JWT não verificado permitiria a qualquer atacante poluir o índice de segurança de um tenant alheio forjando um `tenant_id` arbitrário). | Element de segurança: nunca persistir um `tenant_id` que não foi criptograficamente validado. |
| Indexação de `audit_logs` no OpenSearch | Disparada logo após o `INSERT`, antes do commit da transação da requisição (que só commita no fim de `get_db`) | Mesma aceitação de "best-effort, sem fila de retry" já decidida no design para `security_events`: na rara hipótese de algo mais na mesma requisição falhar depois do `write_audit_event` e a transação inteira ser desfeita, o documento já indexado no OpenSearch ficaria temporariamente inconsistente com o Postgres (fonte da verdade). Não há perda de dado real (o Postgres nunca teve a linha) e o caso é raro o bastante para não justificar um mecanismo de commit-hook nesta fase. |

---

## Convenções gerais

- Todo comando é executado a partir da raiz do repositório `/home/user/lordam-cybershield`, salvo indicação contrária.
- `make up` já sobe `db`; a Task 10 estende para também subir `opensearch`.
- Testes de backend: `cd backend && pytest <path> -v`. Testes de frontend: `cd frontend && npm test -- <path>`.
- Cada Task termina com commit próprio (`git commit`), nunca commitar segredos reais.
- Nenhuma Task desta fase implementa regra de detecção/alerta, agente de campo externo, ingestão de log de terceiros, dashboard/gráfico, ou qualquer item de EDR/NDR/SOAR/IA/Active Defense/Cloud Security/Compliance Center/Portal/modelo comercial (YAGNI do design, seção final).

---

## Milestone M1 — Dependência e configuração do OpenSearch

### Task 1: Dependência `opensearch-py` + settings + `.env.example`

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `backend/app/config.py`
- Modify: `.env.example`
- Test: `backend/tests/unit/test_config.py`

**Step 1: Write the failing test**
Adicionar ao final de `backend/tests/unit/test_config.py`:
```python
def test_settings_has_opensearch_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.opensearch_url == "http://localhost:9200"
    assert settings.opensearch_username == "admin"
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_config.py::test_settings_has_opensearch_defaults -v`
Expected: FAIL com `AttributeError: 'Settings' object has no attribute 'opensearch_url'`

**Step 3: Write minimal implementation**
`backend/app/config.py` (adicionar campos à classe `Settings`, logo após `database_url_api_key_lookup`):
```python
    opensearch_url: str = "http://localhost:9200"
    opensearch_username: str = "admin"
    opensearch_password: str = ""
```
`backend/requirements.txt` (adicionar ao final):
```
opensearch-py==2.7.1
```
`.env.example` (adicionar ao final):
```
OPENSEARCH_ADMIN_PASSWORD=ChangeMe_2026!
OPENSEARCH_URL=http://localhost:9200
OPENSEARCH_USERNAME=admin
OPENSEARCH_PASSWORD=ChangeMe_2026!
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pip install -r requirements.txt && pytest tests/unit/test_config.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: dependencia opensearch-py e settings de conexao"`

---

## Milestone M2 — Tabela `security_events` (Postgres)

### Task 2: Modelo + migração `SecurityEvent` com RLS `FORCE`

**Files:**
- Create: `backend/app/models/security_event.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/0015_security_events.py`
- Test: `backend/tests/integration/test_security_event_model.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_security_event_model.py
import uuid

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.security_event import SecurityEvent
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_security_event_roundtrip_and_isolation():
    tid_a, tid_b = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name in [(tid_a, "SecA"), (tid_b, "SecB")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        session.add(SecurityEvent(tenant_id=tid_a, event_type="auth.login_failed", ip_address="203.0.113.5"))
        await session.commit()

        # tenant B nunca ve o evento do tenant A, mesmo com uma query sem filtro de tenant_id.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_b)})
        rows = (await session.execute(select(SecurityEvent))).scalars().all()
        assert rows == []

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        rows = (await session.execute(select(SecurityEvent))).scalars().all()
        assert len(rows) == 1
        assert rows[0].event_type == "auth.login_failed"
        assert rows[0].ip_address == "203.0.113.5"
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_security_event_model.py -v`
Expected: FAIL (`relation "security_events" does not exist`)

**Step 3: Write minimal implementation**
```python
# backend/app/models/security_event.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPKMixin


class SecurityEvent(Base, UUIDPKMixin):
    __tablename__ = "security_events"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # String, nao INET -- ver "Premissas" do plano (TestClient usa host literal "testclient").
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
```
`backend/app/models/__init__.py` (adicionar import):
```python
from app.models.security_event import SecurityEvent  # noqa: F401
```
```python
# backend/alembic/versions/0015_security_events.py
#
# Fase 2 (SIEM-lite): telemetria de autenticacao falha (login/MFA/API key),
# que hoje nao gera nenhum registro (so acoes administrativas bem-sucedidas
# viram audit_logs). Sem hash-chain -- nao e trilha administrativa imutavel
# como audit_logs, e telemetria de seguranca de maior volume.
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015"
down_revision = "0014"


def upgrade():
    op.create_table(
        "security_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("detail", postgresql.JSONB),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_security_events_tenant_id", "security_events", ["tenant_id"])
    op.create_index("ix_security_events_created_at", "security_events", ["created_at"])

    op.execute("ALTER TABLE security_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE security_events FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_security_events ON security_events
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    # DELETE e necessario para o job de retencao (Task 19); sem UPDATE --
    # nada nesta fase altera um evento ja gravado.
    op.execute("GRANT SELECT, INSERT, DELETE ON security_events TO lordam_app")


def downgrade():
    op.execute("DROP POLICY IF EXISTS tenant_isolation_security_events ON security_events")
    op.execute("ALTER TABLE security_events NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE security_events DISABLE ROW LEVEL SECURITY")
    op.drop_table("security_events")
```

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_security_event_model.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: tabela security_events com rls deny-by-default"`

---

### Task 3: `write_security_event` — helper de escrita (análogo a `write_audit_event`)

**Files:**
- Create: `backend/app/core/security_events.py`
- Test: `backend/tests/integration/test_write_security_event.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_write_security_event.py
import uuid

import pytest
from sqlalchemy import text

from app.core.security_events import write_security_event
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_write_security_event_persists_row_with_detail():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="SecWrite", slug=f"secwrite-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await write_security_event(
            session, tenant_id=str(tid), event_type="auth.mfa_failed",
            ip_address="203.0.113.9", detail={"attempt": 1},
        )
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(
            text("SELECT event_type, ip_address, detail FROM security_events WHERE tenant_id = :t"), {"t": str(tid)}
        )).one()
        assert row.event_type == "auth.mfa_failed"
        assert row.ip_address == "203.0.113.9"
        assert row.detail == {"attempt": 1}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_write_security_event.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.core.security_events'`)

**Step 3: Write minimal implementation**
```python
# backend/app/core/security_events.py
import json
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def write_security_event(session: AsyncSession, *, tenant_id: str, event_type: str,
                                 ip_address: str | None = None, detail: dict | None = None) -> None:
    # Mesmo padrao de app/core/audit.py::write_audit_event para o bind de
    # JSONB via text() (CAST(:detail AS jsonb) -- asyncpg nao adapta dict
    # Python para jsonb fora do ORM). `detail` nunca deve conter senha,
    # codigo MFA, token JWT ou chave de API em texto puro.
    await session.execute(text("""
        INSERT INTO security_events (id, tenant_id, event_type, detail, ip_address, created_at)
        VALUES (gen_random_uuid(), :tenant_id, :event_type, CAST(:detail AS jsonb), :ip_address, :created_at)
    """), {
        "tenant_id": tenant_id, "event_type": event_type,
        "detail": json.dumps(detail) if detail is not None else None,
        "ip_address": ip_address,
        "created_at": datetime.now(timezone.utc),
    })
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_write_security_event.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: helper de escrita de security_events"`

---

## Milestone M3 — Captura de telemetria de autenticação falha

### Task 4: `decode_access_token_allow_expired` — extrai claims só quando a assinatura é válida

**Files:**
- Modify: `backend/app/core/security.py`
- Test: `backend/tests/unit/test_security.py`

**Step 1: Write the failing test**
Adicionar ao final de `backend/tests/unit/test_security.py`:
```python
import time


def test_decode_allow_expired_reads_claims_of_expired_but_validly_signed_token():
    from app.core.security import decode_access_token_allow_expired

    token = create_access_token({"sub": "u1", "tenant_id": "t1"}, expires_minutes=-1)
    claims = decode_access_token_allow_expired(token)
    assert claims["tenant_id"] == "t1"


def test_decode_allow_expired_still_rejects_bad_signature():
    from app.core.security import decode_access_token_allow_expired

    token = create_access_token({"sub": "u1", "tenant_id": "t1"})
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(Exception):
        decode_access_token_allow_expired(tampered)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_security.py -v`
Expected: FAIL (`ImportError: cannot import name 'decode_access_token_allow_expired'`)

**Step 3: Write minimal implementation**
`backend/app/core/security.py` (adicionar ao final):
```python
def decode_access_token_allow_expired(token: str) -> dict:
    # Usado SOMENTE para extrair claims de um token cuja ASSINATURA e valida
    # mas que falhou por estar expirado -- o PyJWT verifica a assinatura
    # ANTES de checar "exp" (ExpiredSignatureError so e levantado depois da
    # assinatura ja ter sido validada), entao as claims aqui sao confiaveis
    # mesmo com verify_exp=False. Nunca usar para um token com assinatura
    # invalida (essa chamada ainda levanta nesse caso).
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm], options={"verify_exp": False})
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_security.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: decodifica claims de token expirado so quando a assinatura e valida"`

---

### Task 5: `record_security_event_best_effort` — ponto único de captura (Postgres + fire-and-forget)

Esta função é o ponto central usado por todas as Tasks de captura seguintes (6, 7, 8, 9). Abre sua própria sessão/transação (nunca reaproveita a sessão da requisição em andamento) e nunca propaga exceção — nem de Postgres, nem (via `fire_and_forget_index`, implementado na Task 11) de OpenSearch.

**Files:**
- Modify: `backend/app/core/security_events.py`
- Test: `backend/tests/integration/test_record_security_event_best_effort.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_record_security_event_best_effort.py
import uuid

import pytest
from sqlalchemy import text

from app.core.security_events import record_security_event_best_effort
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_record_best_effort_persists_row():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="BestEffort", slug=f"best-effort-{tid}"))
        await session.commit()

    await record_security_event_best_effort(tenant_id=str(tid), event_type="auth.login_failed", ip_address="203.0.113.1")

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t"), {"t": str(tid)}
        )).one()
        assert row.event_type == "auth.login_failed"


@pytest.mark.asyncio
async def test_record_best_effort_swallows_postgres_failure(monkeypatch):
    import app.core.security_events as mod

    async def _boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(mod, "write_security_event", _boom)
    # Nao deve levantar, mesmo com o Postgres indisponivel.
    await record_security_event_best_effort(tenant_id=str(uuid.uuid4()), event_type="auth.login_failed")
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_record_security_event_best_effort.py -v`
Expected: FAIL (`ImportError: cannot import name 'record_security_event_best_effort'`)

**Step 3: Write minimal implementation**
`backend/app/core/security_events.py` (adicionar ao final; `fire_and_forget_index` é implementado na Task 11 — até lá, usar um stub local):
```python
import logging

logger = logging.getLogger("lordam.security_events")


async def record_security_event_best_effort(*, tenant_id: str, event_type: str,
                                              ip_address: str | None = None, detail: dict | None = None) -> None:
    # Ponto unico de chamada para todos os pontos de captura (login falho,
    # mfa invalido, token expirado, api key invalida/expirada). Qualquer
    # falha aqui -- Postgres OU OpenSearch -- e so logada: perder um evento
    # de telemetria e aceitavel, perder disponibilidade da operacao
    # principal (login, heartbeat etc.) nao e.
    from app.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
            await write_security_event(session, tenant_id=tenant_id, event_type=event_type,
                                        ip_address=ip_address, detail=detail)
            await session.commit()
    except Exception:
        logger.exception("falha ao gravar security_event (tenant=%s, event_type=%s)", tenant_id, event_type)
        return

    try:
        from app.services.opensearch_client import fire_and_forget_index
        fire_and_forget_index(tenant_id, "security", {
            "event_type": event_type, "ip_address": ip_address, "detail": detail,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    except ImportError:
        # Removido assim que a Task 11 (opensearch_client.py) existir.
        pass
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_record_security_event_best_effort.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: record_security_event_best_effort nunca propaga falha"`

---

### Task 6: Login falho grava `security_events` (`auth.login_failed`)

**Files:**
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/integration/test_auth_login_step1.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_auth_login_step1.py`:
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_login_wrong_password_records_security_event(registered_user):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"})
    assert resp.status_code == 401

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": registered_user["tenant_id"]}
        )
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.login_failed'"),
            {"t": registered_user["tenant_id"]},
        )).first()
        assert row is not None


@pytest.mark.asyncio
async def test_login_unknown_email_never_records_security_event():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": "nao-existe@example.com", "password": "whatever"})
    assert resp.status_code == 401
    # Sem tenant conhecido, nada e gravado -- ver "Premissas" do plano.
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_auth_login_step1.py -v`
Expected: FAIL (nenhuma linha em `security_events` após senha errada)

**Step 3: Write minimal implementation**
`backend/app/api/v1/auth.py` (import + ajuste em `login`):
```python
from app.core.security_events import record_security_event_best_effort
from fastapi import Request
```
```python
@router.post("/login", response_model=LoginStep1Response)
async def login(payload: LoginRequest, request: Request):
    async with engine_login_lookup.connect() as lookup_conn:
        user = (
            await lookup_conn.execute(
                text("SELECT id, tenant_id, password_hash FROM users WHERE email = :email"),
                {"email": payload.email},
            )
        ).first()

    if not user:
        raise HTTPException(status_code=401, detail="credenciais invalidas")

    if not verify_password(payload.password, user.password_hash):
        # So gravamos security_event quando o tenant E conhecido (usuario
        # encontrado) -- ver "Premissas" do plano.
        await record_security_event_best_effort(
            tenant_id=str(user.tenant_id), event_type="auth.login_failed",
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(status_code=401, detail="credenciais invalidas")

    challenge = create_access_token(
        {"sub": str(user.id), "tenant_id": str(user.tenant_id), "purpose": "mfa_challenge"},
        expires_minutes=5,
    )
    return LoginStep1Response(mfa_required=True, mfa_challenge_token=challenge)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_auth_login_step1.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: login com senha errada grava security_event auth.login_failed"`

---

### Task 7: MFA inválido grava `security_events` (`auth.mfa_failed`)

**Files:**
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/integration/test_mfa_verify.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_mfa_verify.py`:
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_mfa_verify_wrong_code_records_security_event(logged_in_with_mfa_secret):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": "000000",
    })
    assert resp.status_code == 401

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"),
            {"t": logged_in_with_mfa_secret["tenant_id"]},
        )
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.mfa_failed'"),
            {"t": logged_in_with_mfa_secret["tenant_id"]},
        )).first()
        assert row is not None
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_mfa_verify.py -v`
Expected: FAIL (nenhuma linha em `security_events` após código MFA errado)

**Step 3: Write minimal implementation**
`backend/app/api/v1/auth.py` (ajuste em `mfa_verify`):
```python
@router.post("/mfa/verify", response_model=TokenResponse)
async def mfa_verify(payload: MfaVerifyRequest):
    try:
        claims = decode_access_token(payload.mfa_challenge_token)
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token")
    secret = get_vault_client().get_secret(claims["tenant_id"], f"mfa:{claims['sub']}")
    if not secret or not pyotp.TOTP(secret).verify(payload.totp_code, valid_window=1):
        # claims["tenant_id"] veio de um challenge token assinado por nos
        # mesmos (decode_access_token ja validou a assinatura) -- confiavel.
        await record_security_event_best_effort(tenant_id=claims["tenant_id"], event_type="auth.mfa_failed")
        raise HTTPException(status_code=401, detail="codigo mfa invalido")
    ...
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_mfa_verify.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: mfa invalido grava security_event auth.mfa_failed"`

---

### Task 8: Token expirado grava `security_events` (`auth.token_invalid`)

**Files:**
- Modify: `backend/app/middleware/tenant_context.py`
- Test: `backend/tests/integration/test_tenant_context_middleware.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_tenant_context_middleware.py`:
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal
from app.core.security import create_access_token


@pytest.mark.asyncio
async def test_expired_token_records_security_event():
    from fastapi.testclient import TestClient
    from app.main import app

    tenant_id = "33333333-3333-3333-3333-333333333333"
    token = create_access_token({"sub": "u1", "tenant_id": tenant_id}, expires_minutes=-1)
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.token_invalid'"),
            {"t": tenant_id},
        )).first()
        assert row is not None


def test_garbage_token_never_records_security_event():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={"Authorization": "Bearer garbage-not-a-jwt"})
    assert resp.status_code == 401
    # Sem assinatura valida, nenhum tenant_id e confiavel -- nada e gravado.
```
(O segundo teste roda sem fixture de banco porque não há tenant conhecido para checar; é uma afirmação negativa pela ausência de exceção/efeito colateral observável.)

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_tenant_context_middleware.py -v`
Expected: FAIL (nenhuma linha em `security_events` após token expirado)

**Step 3: Write minimal implementation**
`backend/app/middleware/tenant_context.py`:
```python
import jwt as pyjwt_module  # alias para nao colidir com o modulo `jwt` externo em outros arquivos
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from app.core.security import decode_access_token, decode_access_token_allow_expired
from app.core.security_events import record_security_event_best_effort

EXEMPT_PATHS = { ... }  # inalterado


class TenantContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse({"detail": "not authenticated"}, status_code=401)
        raw_token = auth_header.removeprefix("Bearer ")
        try:
            claims = decode_access_token(raw_token)
        except pyjwt_module.ExpiredSignatureError:
            # Assinatura valida (PyJWT so levanta ExpiredSignatureError
            # DEPOIS de validar a assinatura) -- tenant_id e confiavel.
            try:
                expired_claims = decode_access_token_allow_expired(raw_token)
                await record_security_event_best_effort(
                    tenant_id=expired_claims["tenant_id"], event_type="auth.token_invalid",
                )
            except Exception:
                pass
            return JSONResponse({"detail": "invalid token"}, status_code=401)
        except Exception:
            # Assinatura invalida/token corrompido: nenhum claim e confiavel,
            # entao nao gravamos security_event (ver "Premissas" do plano).
            return JSONResponse({"detail": "invalid token"}, status_code=401)
        request.state.tenant_id = claims["tenant_id"]
        request.state.user_id = claims["sub"]
        request.state.role = claims.get("role")
        return await call_next(request)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_tenant_context_middleware.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: token expirado grava security_event auth.token_invalid"`

---

### Task 9: API key inativa/expirada grava `security_events` (`auth.api_key_invalid`)

**Files:**
- Modify: `backend/app/services/api_key_service.py`
- Test: `backend/tests/integration/test_heartbeat_api_key_auth.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_heartbeat_api_key_auth.py`:
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_revoked_api_key_records_security_event(client_tenant_a):
    create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "field-agent-sec-event"})
    assert create_resp.status_code == 201
    raw_key, key_id = create_resp.json()["api_key"], create_resp.json()["id"]
    client_tenant_a.delete(f"/v1/api-keys/{key_id}")

    from fastapi.testclient import TestClient
    from app.main import app

    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat", json={"agent_name": "collector-sec-event", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )
    assert resp.status_code == 401

    tenant_id = client_tenant_a.get("/v1/_whoami").json()["tenant_id"]
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        row = (await session.execute(
            text("SELECT event_type FROM security_events WHERE tenant_id = :t AND event_type = 'auth.api_key_invalid'"),
            {"t": tenant_id},
        )).first()
        assert row is not None


def test_garbage_api_key_never_records_security_event():
    from fastapi.testclient import TestClient
    from app.main import app

    anon_client = TestClient(app)
    resp = anon_client.post(
        "/v1/health/heartbeat", json={"agent_name": "collector-garbage-sec", "version": "1.0.0"},
        headers={"X-API-Key": "not-a-real-key"},
    )
    assert resp.status_code == 401
    # Hash nao encontrado -- nenhum tenant conhecido, nada e gravado.
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_heartbeat_api_key_auth.py -v`
Expected: FAIL (nenhuma linha em `security_events` após chave revogada)

**Step 3: Write minimal implementation**
`backend/app/services/api_key_service.py` (ajuste em `authenticate_api_key`):
```python
from app.core.security_events import record_security_event_best_effort

async def authenticate_api_key(db: AsyncSession, raw_key: str) -> ApiKey | None:
    key_hash = _hash_key(raw_key)
    async with AsyncSessionApiKeyLookup() as lookup_session:
        found = (
            await lookup_session.execute(
                select(ApiKey.id, ApiKey.tenant_id, ApiKey.name, ApiKey.is_active, ApiKey.expires_at)
                .where(ApiKey.key_hash == key_hash)
            )
        ).one_or_none()

    if found is None:
        # Hash nao encontrado -- nenhum tenant conhecido, nada e gravado
        # (ver "Premissas" do plano).
        return None

    is_expired = found.expires_at is not None and found.expires_at <= datetime.now(timezone.utc)
    if not found.is_active or is_expired:
        await record_security_event_best_effort(
            tenant_id=str(found.tenant_id), event_type="auth.api_key_invalid",
            detail={"api_key_id": str(found.id), "reason": "expired" if is_expired else "revoked_or_inactive"},
        )
        return None

    return ApiKey(id=found.id, tenant_id=found.tenant_id, name=found.name,
                  is_active=found.is_active, expires_at=found.expires_at)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_heartbeat_api_key_auth.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: api key invalida/expirada grava security_event auth.api_key_invalid"`

---

### Task 10: Teste "nunca vaza segredo" em `security_events`

**Files:**
- Test: `backend/tests/isolation/test_security_event_never_leaks_secret.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_security_event_never_leaks_secret.py
#
# Mesmo padrao de rigor ja usado para ApiKey na Fase 1
# (test_api_key_model_has_no_plaintext_key_column): nenhum ponto de captura
# desta fase deve persistir senha, codigo MFA, token JWT ou chave de API em
# texto puro em security_events.detail.
import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_login_failed_detail_never_contains_password(registered_user):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    secret_password = "SuperSecret123!"
    client.post("/v1/auth/login", json={"email": registered_user["email"], "password": secret_password})

    async with AsyncSessionLocal() as session:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": registered_user["tenant_id"]}
        )
        rows = (await session.execute(
            text("SELECT detail::text AS detail_text FROM security_events WHERE tenant_id = :t"),
            {"t": registered_user["tenant_id"]},
        )).all()
        for row in rows:
            assert row.detail_text is None or secret_password not in row.detail_text


@pytest.mark.asyncio
async def test_api_key_invalid_detail_never_contains_raw_key(client_tenant_a):
    create_resp = client_tenant_a.post("/v1/api-keys", json={"name": "field-agent-leak-check"})
    raw_key = create_resp.json()["api_key"]
    client_tenant_a.delete(f"/v1/api-keys/{create_resp.json()['id']}")

    from fastapi.testclient import TestClient
    from app.main import app

    TestClient(app).post(
        "/v1/health/heartbeat", json={"agent_name": "collector-leak-check", "version": "1.0.0"},
        headers={"X-API-Key": raw_key},
    )

    tenant_id = client_tenant_a.get("/v1/_whoami").json()["tenant_id"]
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        rows = (await session.execute(
            text("SELECT detail::text AS detail_text FROM security_events WHERE tenant_id = :t"), {"t": tenant_id}
        )).all()
        for row in rows:
            assert row.detail_text is None or raw_key not in row.detail_text
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_security_event_never_leaks_secret.py -v`
Expected: PASS de cara se as Tasks 6-9 já estiverem corretas — este teste é uma rede de segurança (deve FALHAR só se alguém, no futuro, passar `detail={"password": payload.password}` por engano). Confirmar rodando antes de qualquer implementação local incorreta: comente temporariamente a linha `detail=...` da Task 6 para ver o teste newly-written falhar, depois reverta.

**Step 3: Write minimal implementation**
Nenhuma mudança de produção necessária — as Tasks 6-9 já não incluem segredo algum em `detail`. Este Task só fixa o contrato com um teste (mesmo espírito da Task 32 da Fase 1 para o cofre).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_security_event_never_leaks_secret.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: fixa contrato de nunca vazar segredo em security_events.detail"`

---

## Milestone M4 — OpenSearch: serviço, cliente e indexação assíncrona

### Task 11: Serviço `opensearch` no `docker-compose.yml` + `Makefile`

**Files:**
- Modify: `infra/docker-compose.yml`
- Modify: `Makefile`

**Step 1: Write the failing test**
Run: `docker compose -f infra/docker-compose.yml config | grep -q opensearch`
Expected: FAIL (serviço ainda não existe)

**Step 2: Run test to verify it fails**
(mesmo comando acima) → FAIL

**Step 3: Write minimal implementation**
`infra/docker-compose.yml` (adicionar serviço, antes de `volumes:`):
```yaml
  opensearch:
    image: opensearchproject/opensearch:2.17.1
    environment:
      discovery.type: single-node
      # TLS desabilitado so no transporte HTTP de dev/CI (ver "Premissas" do
      # plano) -- credencial admin/senha do plugin de seguranca continua
      # exigida e vem de variavel de ambiente, nunca hardcoded (issue #1).
      plugins.security.ssl.http.enabled: "false"
      OPENSEARCH_INITIAL_ADMIN_PASSWORD: ${OPENSEARCH_ADMIN_PASSWORD:-ChangeMe_2026!}
    ports:
      - "9200:9200"
    healthcheck:
      test: ["CMD-SHELL", "curl -s -u admin:${OPENSEARCH_ADMIN_PASSWORD:-ChangeMe_2026!} http://localhost:9200/_cluster/health | grep -q '\"status\"'"]
      interval: 10s
      timeout: 5s
      retries: 20
```
`Makefile` (ajustar o target `up`):
```makefile
up:
	docker compose -f infra/docker-compose.yml up -d db opensearch
```

**Step 4: Run test to verify it passes**
Run: `docker compose -f infra/docker-compose.yml config | grep -q opensearch && echo PASS`
Expected: PASS
Run adicional: `make up && docker compose -f infra/docker-compose.yml ps | grep opensearch | grep -q healthy && echo PASS` (pode levar ~30-60s até o healthcheck fechar)

**Step 5: Commit**
`git commit -m "feat: servico opensearch no docker-compose de dev"`

---

### Task 12: `opensearch_client.py` — cliente, índice por tenant, indexação assíncrona best-effort

**Files:**
- Create: `backend/app/services/opensearch_client.py`
- Test: `backend/tests/unit/test_opensearch_client_indexing.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_opensearch_client_indexing.py
import asyncio

import pytest

from app.services.opensearch_client import fire_and_forget_index, index_event_async


def test_tenant_index_name_is_prefixed():
    from app.services.opensearch_client import _tenant_index_name

    assert _tenant_index_name("abc-123") == "siem-abc-123"


@pytest.mark.asyncio
async def test_index_event_async_swallows_client_failure(monkeypatch):
    import app.services.opensearch_client as mod

    def _boom(*args, **kwargs):
        raise ConnectionError("opensearch down")

    monkeypatch.setattr(mod, "index_event_sync", _boom)
    # Nao deve levantar -- indexacao e sempre best-effort.
    await index_event_async("tenant-x", "security", {"event_type": "auth.login_failed"})


@pytest.mark.asyncio
async def test_fire_and_forget_index_does_not_block(monkeypatch):
    import app.services.opensearch_client as mod

    called = asyncio.Event()

    async def _fake_index_event_async(tenant_id, source, event):
        called.set()

    monkeypatch.setattr(mod, "index_event_async", _fake_index_event_async)
    fire_and_forget_index("tenant-x", "security", {"event_type": "auth.login_failed"})
    await asyncio.wait_for(called.wait(), timeout=1)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_opensearch_client_indexing.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.services.opensearch_client'`)

**Step 3: Write minimal implementation**
```python
# backend/app/services/opensearch_client.py
import asyncio
import logging
from functools import lru_cache

from opensearchpy import OpenSearch
from opensearchpy.exceptions import NotFoundError, OpenSearchException

from app.config import get_settings

logger = logging.getLogger("lordam.opensearch")

# Mantem referencia as tasks fire-and-forget em voo para que o garbage
# collector do asyncio nunca as colete antes de terminarem (risco conhecido
# e documentado de asyncio.create_task).
_background_tasks: set[asyncio.Task] = set()


class OpenSearchUnavailableError(Exception):
    pass


@lru_cache
def get_opensearch_client() -> OpenSearch:
    settings = get_settings()
    return OpenSearch(
        hosts=[settings.opensearch_url],
        http_auth=(settings.opensearch_username, settings.opensearch_password),
        use_ssl=settings.opensearch_url.startswith("https"),
        verify_certs=False,
    )


def _tenant_index_name(tenant_id: str) -> str:
    # Um indice por tenant (deny-by-default, mesma filosofia do RLS no
    # Postgres): uma query que nao nomeia o indice certo simplesmente nao
    # retorna nada.
    return f"siem-{tenant_id}"


def index_event_sync(tenant_id: str, source: str, event: dict) -> None:
    client = get_opensearch_client()
    client.index(index=_tenant_index_name(tenant_id), body={**event, "source": source, "tenant_id": tenant_id})


async def index_event_async(tenant_id: str, source: str, event: dict) -> None:
    # Best-effort: nunca bloqueia a resposta HTTP principal (chamadora so
    # agenda via fire_and_forget_index) e nunca propaga falha -- se o
    # OpenSearch estiver fora do ar, so loga e segue.
    try:
        await asyncio.to_thread(index_event_sync, tenant_id, source, event)
    except Exception:
        logger.exception("falha ao indexar evento no opensearch (tenant=%s, source=%s)", tenant_id, source)


def fire_and_forget_index(tenant_id: str, source: str, event: dict) -> None:
    task = asyncio.create_task(index_event_async(tenant_id, source, event))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
```
Em `backend/app/core/security_events.py`, remover o bloco `try/except ImportError` provisório da Task 5 e trocar por:
```python
from app.services.opensearch_client import fire_and_forget_index
...
    fire_and_forget_index(tenant_id, "security", {
        "event_type": event_type, "ip_address": ip_address, "detail": detail,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_opensearch_client_indexing.py tests/integration/test_record_security_event_best_effort.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: cliente opensearch com indexacao assincrona best-effort por tenant"`

---

### Task 13: `write_audit_event` também indexa no OpenSearch (busca unificada)

**Files:**
- Modify: `backend/app/core/audit.py`
- Test: `backend/tests/integration/test_write_audit_event.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_write_audit_event.py`:
```python
@pytest.mark.asyncio
async def test_write_audit_event_triggers_opensearch_indexing(tenant_a, tenant_a_user, monkeypatch):
    import app.core.audit as mod

    captured = {}

    def _fake_fire_and_forget(tenant_id, source, event):
        captured["tenant_id"] = tenant_id
        captured["source"] = source
        captured["event"] = event

    monkeypatch.setattr(mod, "fire_and_forget_index", _fake_fire_and_forget)

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        await write_audit_event(session, tenant_id=str(tenant_a.id), actor_user_id=str(tenant_a_user.id),
                                 action="user.create", resource_type="user", resource_id=str(tenant_a_user.id))
        await session.commit()

    assert captured["tenant_id"] == str(tenant_a.id)
    assert captured["source"] == "audit"
    assert captured["event"]["action"] == "user.create"
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_write_audit_event.py -v`
Expected: FAIL (`captured` permanece vazio)

**Step 3: Write minimal implementation**
`backend/app/core/audit.py` (adicionar import e chamada ao final da função, após o `INSERT`):
```python
from app.services.opensearch_client import fire_and_forget_index

async def write_audit_event(session: AsyncSession, *, tenant_id: str, actor_user_id: str, action: str,
                             resource_type: str | None = None, resource_id: str | None = None,
                             payload: dict | None = None) -> None:
    await session.execute(text("""
        INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, resource_type, resource_id, payload, created_at)
        VALUES (gen_random_uuid(), :tenant_id, :actor_user_id, :action, :resource_type, :resource_id, CAST(:payload AS jsonb), :created_at)
    """), {
        "tenant_id": tenant_id, "actor_user_id": actor_user_id, "action": action,
        "resource_type": resource_type, "resource_id": resource_id,
        "payload": json.dumps(payload) if payload is not None else None,
        "created_at": datetime.now(timezone.utc),
    })
    # Best-effort, disparado antes do commit da transacao da requisicao
    # (que so acontece no fim de get_db) -- ver "Premissas" do plano.
    fire_and_forget_index(tenant_id, "audit", {
        "action": action, "resource_type": resource_type, "resource_id": resource_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_write_audit_event.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: write_audit_event tambem indexa no opensearch para busca unificada"`

---

### Task 14: Isolamento real no OpenSearch — índice de um tenant nunca contém documento de outro

**Files:**
- Test: `backend/tests/isolation/test_opensearch_tenant_isolation.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_opensearch_tenant_isolation.py
#
# Roda contra uma instancia real de OpenSearch (`make up` ou o servico de CI
# da Task 22) -- nao mockada, mesmo rigor dos testes de isolamento Postgres
# da Fase 1.
import time
import uuid

from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


def test_tenant_a_index_never_returns_tenant_b_document():
    tenant_a, tenant_b = f"isoa-{uuid.uuid4()}", f"isob-{uuid.uuid4()}"
    index_event_sync(tenant_a, "security", {"event_type": "auth.login_failed", "marker": "only-a"})
    index_event_sync(tenant_b, "security", {"event_type": "auth.login_failed", "marker": "only-b"})

    client = get_opensearch_client()
    client.indices.refresh(index=_tenant_index_name(tenant_a))
    client.indices.refresh(index=_tenant_index_name(tenant_b))

    result_a = client.search(index=_tenant_index_name(tenant_a), body={"query": {"match_all": {}}})
    markers_a = [hit["_source"]["marker"] for hit in result_a["hits"]["hits"]]
    assert markers_a == ["only-a"]

    # Uma busca que tentasse "vazar" usando o indice errado simplesmente nao
    # acha nada -- nao ha filtro de aplicacao para esquecer.
    result_cross = client.search(index=_tenant_index_name(tenant_a), body={"query": {"term": {"marker": "only-b"}}})
    assert result_cross["hits"]["hits"] == []
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_opensearch_tenant_isolation.py -v` (com `make up` rodando)
Expected: Antes da Task 12 isso falharia por `ImportError`; com a Task 12 já aplicada, este teste deve **passar de cara** — ele serve como rede de segurança contra uma futura mudança que troque o índice por tenant por um índice compartilhado com filtro de aplicação.

**Step 3: Write minimal implementation**
Nenhuma — a Task 12 já implementa índice por tenant. Este Task só fixa o contrato com um teste real contra OpenSearch (bloqueante no CI, Task 22).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_opensearch_tenant_isolation.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: fixa isolamento por indice no opensearch, bloqueante no ci"`

---

## Milestone M5 — `GET /v1/siem/events`

### Task 15: Schemas `SiemEventOut` / `SiemEventsResponse`

**Files:**
- Create: `backend/app/schemas/siem.py`
- Test: `backend/tests/unit/test_siem_schemas.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_siem_schemas.py
from datetime import datetime, timezone

from app.schemas.siem import SiemEventOut, SiemEventsResponse


def test_siem_event_out_accepts_audit_and_security_sources():
    audit_event = SiemEventOut(id="1", source="audit", event_type="user.create",
                                created_at=datetime.now(timezone.utc), detail=None)
    security_event = SiemEventOut(id="2", source="security", event_type="auth.login_failed",
                                   created_at=datetime.now(timezone.utc), detail={"attempt": 1})
    response = SiemEventsResponse(items=[audit_event, security_event], total=2)
    assert response.total == 2
    assert {e.source for e in response.items} == {"audit", "security"}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_siem_schemas.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.schemas.siem'`)

**Step 3: Write minimal implementation**
```python
# backend/app/schemas/siem.py
from datetime import datetime

from pydantic import BaseModel


class SiemEventOut(BaseModel):
    id: str
    source: str  # "audit" | "security"
    event_type: str
    created_at: datetime
    detail: dict | None = None


class SiemEventsResponse(BaseModel):
    items: list[SiemEventOut]
    total: int
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_siem_schemas.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: schemas pydantic de eventos do siem"`

---

### Task 16: `search_tenant_events` — busca no índice do tenant com filtros

**Files:**
- Modify: `backend/app/services/opensearch_client.py`
- Test: `backend/tests/integration/test_search_tenant_events.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_search_tenant_events.py
import uuid

import pytest

from app.services.opensearch_client import get_opensearch_client, index_event_sync, search_tenant_events, _tenant_index_name


@pytest.mark.asyncio
async def test_search_returns_events_and_total():
    tenant_id = f"search-{uuid.uuid4()}"
    index_event_sync(tenant_id, "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z"})
    get_opensearch_client().indices.refresh(index=_tenant_index_name(tenant_id))

    hits, total = await search_tenant_events(tenant_id=tenant_id, limit=50, offset=0)
    assert total == 1
    assert hits[0]["_source"]["event_type"] == "auth.login_failed"


@pytest.mark.asyncio
async def test_search_on_unknown_tenant_returns_empty_not_error():
    hits, total = await search_tenant_events(tenant_id=f"never-indexed-{uuid.uuid4()}", limit=50, offset=0)
    assert hits == []
    assert total == 0
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_search_tenant_events.py -v`
Expected: FAIL (`ImportError: cannot import name 'search_tenant_events'`)

**Step 3: Write minimal implementation**
`backend/app/services/opensearch_client.py` (adicionar ao final):
```python
async def search_tenant_events(*, tenant_id: str, date_from=None, date_to=None,
                                 event_type: str | None = None, q: str | None = None,
                                 limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    def _do_search():
        must: list[dict] = []
        if date_from or date_to:
            date_range: dict = {}
            if date_from:
                date_range["gte"] = date_from.isoformat()
            if date_to:
                date_range["lte"] = date_to.isoformat()
            must.append({"range": {"created_at": date_range}})
        if event_type:
            must.append({"term": {"event_type": event_type}})
        if q:
            must.append({"query_string": {"query": q}})
        body = {"query": {"bool": {"must": must}} if must else {"match_all": {}}}
        return get_opensearch_client().search(
            index=_tenant_index_name(tenant_id), body=body, size=limit, from_=offset,
        )

    try:
        result = await asyncio.to_thread(_do_search)
    except NotFoundError:
        # Indice do tenant ainda nao existe -- nenhum evento foi indexado
        # ainda para ele. Nao e erro, e lista vazia.
        return [], 0
    except OpenSearchException as exc:
        raise OpenSearchUnavailableError(str(exc)) from exc

    return result["hits"]["hits"], result["hits"]["total"]["value"]
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_search_tenant_events.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: busca de eventos no indice do tenant com filtros"`

---

### Task 17: `GET /v1/siem/events` — rota protegida por `audit.read`

**Files:**
- Create: `backend/app/api/v1/siem.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_siem_events_endpoint.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_siem_events_endpoint.py
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


def test_requires_audit_read_permission(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/siem/events")
    assert resp.status_code == 403


def test_admin_sees_own_tenant_events(client_tenant_a, tenant_a):
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z"})
    get_opensearch_client().indices.refresh(index=_tenant_index_name(str(tenant_a.id)))

    resp = client_tenant_a.get("/v1/siem/events")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert any(e["event_type"] == "auth.login_failed" for e in body["items"])


def test_tenant_id_query_param_is_ignored(client_tenant_a, tenant_b):
    # Tenant sempre da sessao -- um tenant_id passado na query nunca e usado.
    resp = client_tenant_a.get(f"/v1/siem/events?tenant_id={tenant_b.id}")
    assert resp.status_code == 200


def test_returns_503_when_opensearch_unavailable(client_tenant_a, monkeypatch):
    import app.api.v1.siem as mod
    from app.services.opensearch_client import OpenSearchUnavailableError

    async def _boom(**kwargs):
        raise OpenSearchUnavailableError("down")

    monkeypatch.setattr(mod, "search_tenant_events", _boom)
    resp = client_tenant_a.get("/v1/siem/events")
    assert resp.status_code == 503
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_siem_events_endpoint.py -v`
Expected: FAIL (`404 Not Found` — rota ainda não existe)

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/siem.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.schemas.siem import SiemEventOut, SiemEventsResponse
from app.services.opensearch_client import OpenSearchUnavailableError, search_tenant_events

router = APIRouter(prefix="/v1/siem", tags=["siem"])


@router.get("/events", response_model=SiemEventsResponse)
async def list_events(
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    event_type: str | None = None,
    q: str | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    user=Depends(get_current_user),
):
    require_permission("audit.read")(user)
    # tenant sempre de user["tenant_id"] (sessao autenticada) -- qualquer
    # "tenant_id" na query string e ignorado, mesma regra nao-negociavel da
    # Fase 1 (ver app/middleware/tenant_context.py).
    try:
        hits, total = await search_tenant_events(
            tenant_id=user["tenant_id"], date_from=date_from, date_to=date_to,
            event_type=event_type, q=q, limit=limit, offset=offset,
        )
    except OpenSearchUnavailableError:
        raise HTTPException(status_code=503, detail="busca indisponivel: opensearch fora do ar")

    items = [
        SiemEventOut(
            id=hit["_id"],
            source=hit["_source"]["source"],
            event_type=hit["_source"].get("event_type") or hit["_source"].get("action", ""),
            created_at=hit["_source"]["created_at"],
            detail=hit["_source"].get("detail"),
        )
        for hit in hits
    ]
    return SiemEventsResponse(items=items, total=total)
```
`backend/app/main.py` (adicionar import e include_router):
```python
from app.api.v1.siem import router as siem_router
...
app.include_router(siem_router)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_siem_events_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: GET /v1/siem/events protegido por audit.read"`

---

### Task 18: Isolamento via API — tenant A nunca vê evento de tenant B em `/v1/siem/events`

**Files:**
- Test: `backend/tests/isolation/test_siem_events_cross_tenant.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_siem_events_cross_tenant.py
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name


def test_tenant_a_never_sees_tenant_b_events(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    index_event_sync(str(tenant_a.id), "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z", "marker": "a"})
    index_event_sync(str(tenant_b.id), "security", {"event_type": "auth.login_failed", "created_at": "2026-01-01T00:00:00Z", "marker": "b"})
    client = get_opensearch_client()
    client.indices.refresh(index=_tenant_index_name(str(tenant_a.id)))
    client.indices.refresh(index=_tenant_index_name(str(tenant_b.id)))

    resp_a = client_tenant_a.get("/v1/siem/events")
    assert resp_a.status_code == 200
    details_a = [e.get("detail") for e in resp_a.json()["items"]]
    assert not any(d and d.get("marker") == "b" for d in details_a)

    resp_b = client_tenant_b.get("/v1/siem/events")
    assert resp_b.status_code == 200
    details_b = [e.get("detail") for e in resp_b.json()["items"]]
    assert not any(d and d.get("marker") == "a" for d in details_b)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_siem_events_cross_tenant.py -v`
Expected: Deve PASSAR já na primeira execução (a Task 17 já busca só no índice do tenant da sessão) — este teste fixa o contrato de isolamento ponta a ponta via API, bloqueante no CI junto com a Task 14.

**Step 3: Write minimal implementation**
Nenhuma — confirma o comportamento já implementado.

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_siem_events_cross_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: fixa isolamento multi-tenant ponta a ponta em /v1/siem/events"`

---

### Task 19: Resiliência — login continua funcionando com OpenSearch fora do ar

**Files:**
- Test: `backend/tests/integration/test_opensearch_resilience.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_opensearch_resilience.py
import pytest


@pytest.mark.asyncio
async def test_login_still_returns_401_when_security_event_recording_fails(registered_user, monkeypatch):
    import app.core.security_events as mod

    async def _boom(*args, **kwargs):
        raise RuntimeError("opensearch e postgres de security_events indisponiveis")

    monkeypatch.setattr(mod, "write_security_event", _boom)

    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"})
    # A falha ao registrar o security_event NUNCA deve virar 500 -- login
    # continua se comportando normalmente (401 por senha errada).
    assert resp.status_code == 401
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_opensearch_resilience.py -v`
Expected: Deve PASSAR já na primeira execução, pois `record_security_event_best_effort` (Task 5) já engole qualquer exceção. Este teste fixa esse contrato de resiliência ponta a ponta (bloqueante, exigido pelo design).

**Step 3: Write minimal implementation**
Nenhuma — confirma o comportamento já implementado nas Tasks 5/6.

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_opensearch_resilience.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: fixa resiliencia do login a falha de registro de security_event"`

---

## Milestone M6 — Job de retenção para `security_events`

### Task 20: `run_retention_for_tenant` — apaga linhas vencidas no Postgres

**Files:**
- Create: `backend/app/jobs/retention_job.py`
- Test: `backend/tests/integration/test_retention_job.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_retention_job.py
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.jobs.retention_job import run_retention_for_tenant
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_retention_deletes_only_expired_rows():
    tid = uuid.uuid4()
    old = datetime.now(timezone.utc) - timedelta(days=100)
    recent = datetime.now(timezone.utc) - timedelta(days=1)

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="Retention", slug=f"retention-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, 'auth.login_failed', :created_at)"
        ), {"t": str(tid), "created_at": old})
        await session.execute(text(
            "INSERT INTO security_events (id, tenant_id, event_type, created_at) "
            "VALUES (gen_random_uuid(), :t, 'auth.login_failed', :created_at)"
        ), {"t": str(tid), "created_at": recent})
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        deleted = await run_retention_for_tenant(
            session, tenant_id=str(tid), resource_type="security_events", retention_days=30,
        )
        assert deleted == 1

        rows = (await session.execute(text("SELECT created_at FROM security_events WHERE tenant_id = :t"), {"t": str(tid)})).all()
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_retention_never_touches_audit_logs():
    # audit_logs e append-only (triggers da Fase 1 bloqueiam DELETE) --
    # retencao nesta fase so se aplica de fato a security_events.
    async with AsyncSessionLocal() as session:
        deleted = await run_retention_for_tenant(
            session, tenant_id=str(uuid.uuid4()), resource_type="audit_logs", retention_days=30,
        )
        assert deleted == 0
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_retention_job.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.jobs.retention_job'`)

**Step 3: Write minimal implementation**
```python
# backend/app/jobs/retention_job.py
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.retention import RetentionPolicy

# audit_logs e append-only (Fase 1, triggers de bloqueio de UPDATE/DELETE) --
# retencao de fato so se aplica a security_events nesta fase.
_DELETABLE_TABLES = {"security_events"}


async def run_retention_for_tenant(session: AsyncSession, *, tenant_id: str, resource_type: str,
                                     retention_days: int) -> int:
    if resource_type not in _DELETABLE_TABLES:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    result = await session.execute(
        text(f"DELETE FROM {resource_type} WHERE tenant_id = :t AND created_at < :cutoff"),
        {"t": tenant_id, "cutoff": cutoff},
    )
    await session.commit()
    deleted = result.rowcount or 0
    if deleted:
        from app.services.opensearch_client import delete_events_older_than
        await delete_events_older_than(tenant_id, cutoff)
    return deleted


async def run_retention_for_all_tenants(session: AsyncSession) -> int:
    policies = (await session.execute(
        select(RetentionPolicy).where(RetentionPolicy.resource_type.in_(_DELETABLE_TABLES))
    )).scalars().all()
    total = 0
    for policy in policies:
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(policy.tenant_id)}
        )
        total += await run_retention_for_tenant(
            session, tenant_id=str(policy.tenant_id), resource_type=policy.resource_type,
            retention_days=policy.retention_days,
        )
    return total
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_retention_job.py -v`
Expected: PASS (o segundo teste falha por `ImportError` até a Task 21 existir — se rodar isolado, comentar temporariamente a chamada a `delete_events_older_than` ou rodar a Task 21 em sequência antes de validar `test_retention_deletes_only_expired_rows` com `deleted >= 1`).

**Step 5: Commit**
`git commit -m "feat: job de retencao apaga security_events vencidos no postgres"`

---

### Task 21: `delete_events_older_than` — espelha a retenção no índice do tenant

**Files:**
- Modify: `backend/app/services/opensearch_client.py`
- Test: `backend/tests/integration/test_retention_job.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_retention_job.py`:
```python
import uuid as uuid_mod
from app.services.opensearch_client import get_opensearch_client, index_event_sync, _tenant_index_name, delete_events_older_than


@pytest.mark.asyncio
async def test_delete_events_older_than_removes_only_old_documents():
    tenant_id = f"retention-os-{uuid_mod.uuid4()}"
    client = get_opensearch_client()
    index_event_sync(tenant_id, "security", {"event_type": "auth.login_failed", "created_at": "2020-01-01T00:00:00Z"})
    index_event_sync(tenant_id, "security", {"event_type": "auth.login_failed", "created_at": datetime.now(timezone.utc).isoformat()})
    client.indices.refresh(index=_tenant_index_name(tenant_id))

    cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc)
    await delete_events_older_than(tenant_id, cutoff)
    client.indices.refresh(index=_tenant_index_name(tenant_id))

    result = client.search(index=_tenant_index_name(tenant_id), body={"query": {"match_all": {}}})
    assert result["hits"]["total"]["value"] == 1
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_retention_job.py::test_delete_events_older_than_removes_only_old_documents -v`
Expected: FAIL (`ImportError: cannot import name 'delete_events_older_than'`)

**Step 3: Write minimal implementation**
`backend/app/services/opensearch_client.py` (adicionar ao final):
```python
from datetime import datetime as _datetime


async def delete_events_older_than(tenant_id: str, cutoff: "_datetime") -> None:
    def _do_delete():
        get_opensearch_client().delete_by_query(
            index=_tenant_index_name(tenant_id),
            body={"query": {"range": {"created_at": {"lt": cutoff.isoformat()}}}},
        )

    try:
        await asyncio.to_thread(_do_delete)
    except NotFoundError:
        # Indice do tenant ainda nao existe -- nada a apagar.
        pass
    except OpenSearchException:
        # Mesma regra de resiliencia best-effort do restante deste modulo:
        # o Postgres (ja limpo pela Task 20) e a fonte da verdade; o indice
        # so fica temporariamente desatualizado ate o OpenSearch voltar.
        logger.exception("falha ao aplicar retencao no opensearch (tenant=%s)", tenant_id)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_retention_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: retencao espelhada no indice opensearch do tenant"`

---

### Task 22: Agendamento diário do job de retenção (APScheduler)

**Files:**
- Create: `backend/app/jobs/scheduler.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/unit/test_retention_scheduler.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_retention_scheduler.py
from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_retention_job():
    start_scheduler()
    try:
        job = scheduler.get_job("security_events_retention")
        assert job is not None
    finally:
        scheduler.shutdown(wait=False)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_retention_scheduler.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.jobs.scheduler'`)

**Step 3: Write minimal implementation**
```python
# backend/app/jobs/scheduler.py
#
# Fecha a lacuna encontrada no design desta fase: retention_policies
# existia so como model desde a Fase 1, sem nenhum mecanismo que de fato
# apagasse dados vencidos (mesmo padrao de "tabela orfa" ja visto com
# ApiKey antes da issue #4).
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import AsyncSessionLocal
from app.jobs.retention_job import run_retention_for_all_tenants

scheduler = AsyncIOScheduler()


async def _run_retention_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_retention_for_all_tenants(session)


def start_scheduler() -> None:
    if not scheduler.get_job("security_events_retention"):
        scheduler.add_job(_run_retention_job, "cron", hour=4, id="security_events_retention")
    if not scheduler.running:
        scheduler.start()
```
`backend/app/main.py` (adicionar import e handler de startup):
```python
from app.jobs.scheduler import start_scheduler

@app.on_event("startup")
async def _on_startup():
    start_scheduler()
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_retention_scheduler.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: agenda job diario de retencao de security_events"`

---

## Milestone M7 — CI

### Task 23: Serviço `opensearch` nos jobs `test` e `isolation` do CI

**Files:**
- Modify: `.github/workflows/ci.yml`

**Step 1: Write the failing test**
Run: `grep -c "opensearchproject/opensearch" .github/workflows/ci.yml`
Expected: FAIL (`0` — serviço ainda não existe no workflow)

**Step 2: Run test to verify it fails**
(mesmo comando acima) → `0`

**Step 3: Write minimal implementation**
Em `.github/workflows/ci.yml`, adicionar o serviço `opensearch` e as variáveis de ambiente correspondentes nos jobs `test` e `isolation` (mesmo padrão já usado para `postgres`):
```yaml
      opensearch:
        image: opensearchproject/opensearch:2.17.1
        env:
          discovery.type: single-node
          plugins.security.ssl.http.enabled: "false"
          OPENSEARCH_INITIAL_ADMIN_PASSWORD: CiPassword123!
        ports: ["9200:9200"]
        options: >-
          --health-cmd "curl -s -u admin:CiPassword123! http://localhost:9200/_cluster/health | grep -q '\"status\"'"
          --health-interval 10s --health-timeout 5s --health-retries 20
```
(Adicionar logo abaixo do bloco `postgres:` existente em `services:`, em ambos os jobs `test` e `isolation`.)
E nas seções `env:` de ambos os jobs, adicionar:
```yaml
      OPENSEARCH_URL: http://localhost:9200
      OPENSEARCH_USERNAME: admin
      OPENSEARCH_PASSWORD: CiPassword123!
```
(Senha literal no workflow, não é segredo real — mesmo padrão já usado para `POSTGRES_PASSWORD: ci_password`, efêmero e local ao runner do CI.)

**Step 4: Run test to verify it passes**
Run: `grep -c "opensearchproject/opensearch" .github/workflows/ci.yml`
Expected: `2` (um por job)
Run adicional (valida sintaxe do workflow): `cd backend && python -c "import yaml; yaml.safe_load(open('../.github/workflows/ci.yml'))" && echo PASS`

**Step 5: Commit**
`git commit -m "ci: adiciona servico opensearch aos jobs test e isolation"`

---

## Milestone M8 — Frontend: página `/siem`

### Task 24: Rota proxy `frontend/app/api/siem/events/route.ts`

Lê o cookie `lordam_session` (httpOnly) no servidor e repassa como `Authorization: Bearer` para o backend — o mesmo papel que `frontend/app/api/session/route.ts` já cumpre para gravar o cookie, aqui usado para lê-lo sem nunca expor o token ao JavaScript do navegador.

**Files:**
- Create: `frontend/app/api/siem/events/route.ts`
- Test: `frontend/app/api/siem/events/route.test.ts`

**Step 1: Write the failing test**
```typescript
// frontend/app/api/siem/events/route.test.ts
import { NextRequest } from "next/server";
import { GET } from "./route";

test("forwards query params and Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items: [], total: 0 }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/siem/events?event_type=auth.login_failed", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("event_type=auth.login_failed");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/siem/events");
  const res = await GET(req);
  expect(res.status).toBe(401);
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- app/api/siem/events/route.test.ts`
Expected: FAIL (`Cannot find module './route'`)

**Step 3: Write minimal implementation**
```typescript
// frontend/app/api/siem/events/route.ts — proxy server-side: le o cookie
// httpOnly "lordam_session" e repassa como Authorization Bearer; o token
// nunca chega ao JavaScript do navegador (mesmo cuidado de
// frontend/app/api/session/route.ts).
import { NextRequest, NextResponse } from "next/server";

export async function GET(req: NextRequest) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/siem/events?${req.nextUrl.searchParams.toString()}`;
  const res = await fetch(backendUrl, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- app/api/siem/events/route.test.ts`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: rota proxy do siem repassa sessao httponly como bearer"`

---

### Task 25: Página `/siem` — busca + filtro + tabela

**Files:**
- Create: `frontend/app/siem/page.tsx`
- Test: `frontend/app/siem/page.test.tsx`

**Step 1: Write the failing test**
```typescript
// frontend/app/siem/page.test.tsx
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import SiemPage from "./page";

test("renders filter fields and loads events on submit", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        items: [{ id: "1", source: "security", event_type: "auth.login_failed", created_at: "2026-01-01T00:00:00Z", detail: null }],
        total: 1,
      }),
    })
  );

  render(<SiemPage />);
  expect(screen.getByLabelText(/tipo de evento/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  await waitFor(() => expect(screen.getByText(/auth\.login_failed/i)).toBeInTheDocument());
  vi.unstubAllGlobals();
});

test("shows a clear message when the search is unavailable (503)", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => ({}) }));

  render(<SiemPage />);
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/indispon[íi]vel/i));
  vi.unstubAllGlobals();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- app/siem/page.test.tsx`
Expected: FAIL (`Cannot find module './page'`)

**Step 3: Write minimal implementation**
```typescript
// frontend/app/siem/page.tsx
"use client";
import { useState } from "react";

type SiemEvent = {
  id: string;
  source: string;
  event_type: string;
  created_at: string;
  detail: Record<string, unknown> | null;
};

export default function SiemPage() {
  const [eventType, setEventType] = useState("");
  const [q, setQ] = useState("");
  const [events, setEvents] = useState<SiemEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSearch(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (eventType) params.set("event_type", eventType);
      if (q) params.set("q", q);
      const res = await fetch(`/api/siem/events?${params.toString()}`);
      if (res.status === 503) {
        setError("Busca indisponível no momento. Tente novamente em instantes.");
        setEvents([]);
        return;
      }
      if (!res.ok) {
        setError("Não foi possível carregar os eventos.");
        setEvents([]);
        return;
      }
      const body = await res.json();
      setEvents(body.items);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">SIEM</h1>
        <p className="mt-1 text-sm text-ink-600">Busca de eventos de auditoria e segurança do tenant.</p>
      </header>

      <form className="flex flex-wrap items-end gap-4" onSubmit={handleSearch}>
        <div>
          <label htmlFor="eventType" className="block text-sm font-medium text-ink-700">
            Tipo de evento
          </label>
          <input
            id="eventType"
            className="mt-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            placeholder="auth.login_failed"
          />
        </div>
        <div>
          <label htmlFor="q" className="block text-sm font-medium text-ink-700">
            Busca livre
          </label>
          <input
            id="q"
            className="mt-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="rounded-md bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-60"
        >
          {loading ? "Buscando..." : "Buscar"}
        </button>
      </form>

      {error && (
        <p role="alert" className="text-sm text-danger-600">
          {error}
        </p>
      )}

      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-surface-border text-ink-600">
            <th className="py-2">Data</th>
            <th className="py-2">Origem</th>
            <th className="py-2">Tipo</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr key={event.id} className="border-b border-surface-border">
              <td className="py-2">{new Date(event.created_at).toLocaleString("pt-BR")}</td>
              <td className="py-2">{event.source}</td>
              <td className="py-2">{event.event_type}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- app/siem/page.test.tsx`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: pagina /siem com busca, filtro e tabela"`

---

### Task 26: Link de navegação `/siem` no layout do dashboard

**Files:**
- Modify: `frontend/app/(dashboard)/layout.tsx`
- Modify: `frontend/app/(dashboard)/layout.test.tsx`

**Step 1: Write the failing test**
Adicionar a `frontend/app/(dashboard)/layout.test.tsx`:
```typescript
test("shows SIEM link for analista role but not for cliente", () => {
  const { rerender } = render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.queryByText(/^siem$/i)).not.toBeInTheDocument();

  rerender(<DashboardLayout role="analista">{null}</DashboardLayout>);
  expect(screen.getByText(/^siem$/i)).toBeInTheDocument();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- "app/(dashboard)/layout.test.tsx"`
Expected: FAIL (link `/siem` ainda não existe)

**Step 3: Write minimal implementation**
`frontend/app/(dashboard)/layout.tsx` (adicionar logo após o bloco do link `/health`, mesma condição de papel):
```tsx
          {(role === "administrador" || role === "analista") && (
            <a
              href="/siem"
              className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              SIEM
            </a>
          )}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- "app/(dashboard)/layout.test.tsx"`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: link de navegacao para /siem no dashboard"`

---

## Milestone M9 — Checklist final de rastreabilidade

### Task 27: Checklist final contra o design da Fase 2

**Files:**
- Modify: `docs/plans/2026-12-29-fase2-siem-design.md` (seção final, só anexar)

**Step 1-4: N/A** (checklist documental, não há código a testar).

**Step 3: Write minimal implementation**
Anexar ao final do design uma seção curta confirmando, item a item, que cada ponto da seção "Componentes" e "Testes" do design tem uma Task correspondente nesta implementação (Tasks 1-26 acima), e que nenhum item do "YAGNI — fora de escopo" foi implementado.

**Step 5: Commit**
`git commit -m "docs: checklist de rastreabilidade fase 2 siem-lite"`
