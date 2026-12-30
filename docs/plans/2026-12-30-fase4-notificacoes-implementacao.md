# Fase 4 — Notificações de Alertas por E-mail — Implementation Plan

**Goal:** A partir dos `alerts` já existentes (Fase 3), notificar por e-mail os usuários com `alerts.manage` (administrador/analista) de um tenant quando um alerta é criado, reconhecido ou resolvido — via uma tabela nova `notifications` (fila, não envio inline) processada por um job periódico novo com retry limitado (3 tentativas, 5 minutos de intervalo mínimo), expondo o status mais recente de notificação de cada alerta em `GET /v1/alerts` e um badge simples na página `/alertas`, sem canais além de e-mail, sem lista de destinatários configurável e sem tela de histórico dedicada.

**Architecture:** Dois pontos de enqueue pontuais gravam linhas em `notifications` (status `"pendente"`, uma por destinatário) dentro da MESMA transação/contexto de tenant já ativo: `evaluate_rule_for_tenant` (`app/jobs/detection_job.py`, só no branch de criação de um `Alert` novo — nunca no branch de dedup/atualização) e `PATCH /v1/alerts/{id}` (`app/api/v1/alerts.py`, só quando o status muda de fato). Os destinatários são resolvidos por uma consulta nova (`app/services/notification_service.py`) que junta `users`/`user_roles`/`roles` pelos papéis `administrador`/`analista` — sem role de banco nova, porque a sessão já está no contexto de tenant certo em ambos os pontos (RLS cobre o isolamento, mesmo padrão de `GET /v1/users`). Um job periódico novo (`app/jobs/notification_dispatch_job.py`, mesmo padrão APScheduler/`list_active_tenant_ids()` dos jobs de detecção/retenção, a cada 2 minutos) varre `notifications` pendentes/falhadas por tenant, envia via SMTP genérico (`app/services/email_client.py`, `smtplib` da stdlib — nenhuma dependência nova) e atualiza `status`/`retry_count`/`last_attempt_at`, parando após a 3ª falha (`"falhou_definitivo"`). `GET /v1/alerts` ganha `last_notification_status` via uma consulta `DISTINCT ON` (Postgres) pela notificação mais recente de cada alerta. O frontend ganha uma coluna de badge nova na tabela já existente de `/alertas` — sem tela nova, sem rota de API nova no frontend.

**Tech Stack:** Reaproveita 100% a stack das Fases 1-3 (Python 3.12 + FastAPI + SQLAlchemy async + PostgreSQL 16 com RLS + APScheduler + Next.js 16/React 19) — nenhuma dependência nova (envio de e-mail via `smtplib`, parte da stdlib). Única peça de infraestrutura nova: a tabela `notifications` (migração Alembic `0019`) — nenhuma role Postgres nova, porque (ao contrário dos jobs de detecção/retenção) a descoberta de destinatários nunca precisa rodar ANTES de `app.current_tenant_id` estar setado.

---

## 0. Premissas e decisões de implementação (preenchem lacunas do design que não fixam um valor exato)

| Item | Decisão | Motivo |
|---|---|---|
| **Nenhuma role Postgres nova** (ao contrário das Fases 2/3) | `list_alert_recipient_emails` (Task 3) roda dentro da MESMA sessão/transação que já está com `app.current_tenant_id` setado — tanto no job de detecção (dentro do loop por tenant de `run_detection_for_all_tenants`) quanto no `PATCH /v1/alerts/{id}` (dentro de `get_db`, que já seta o tenant da sessão autenticada). Nenhum dos dois pontos de enqueue tem o problema de "ovo e galinha" que justificou `lordam_login_lookup`/`lordam_api_key_lookup`/`lordam_retention_lookup`/`lordam_tenant_lookup` — aqui o tenant já é conhecido antes de resolver os destinatários. O job de dispatch (Task 13) continua usando `list_active_tenant_ids()` (já existente, Fase 3) só para iterar tenants ativos, igual ao job de detecção. |
| **Nenhuma mudança no `.github/workflows/ci.yml`** | Consequência direta do item acima (sem role nova, sem `DATABASE_URL_*` nova) — e as novas env vars de SMTP/`APP_BASE_URL` (Task 2) têm defaults seguros em `Settings`, então os jobs `test`/`isolation` continuam passando sem precisar defini-las. Nenhum teste desta fase abre uma conexão SMTP real: todos os testes de envio mockam `send_email` (job de dispatch) ou `smtplib.SMTP` (Task 8) — não há servidor SMTP no `docker-compose`/CI, por design (YAGNI). |
| **Próxima revisão Alembic livre: `0019`** | Cabeçalho de down_revision em `alembic/versions/0018_tenant_lookup_role.py` confirma `0018` como head atual — `0019_notifications.py` encadeia a partir dele. |
| **`notifications.status`/`retry_count` sem `CHECK` constraint nem Python-side `default=`** | Mesmo padrão de `alerts.status` (Fase 3): `server_default` no `mapped_column` (mirrorando a migração) é suficiente — quando `enqueue_notification` cria `Notification(...)` sem passar `status`/`retry_count`, o SQLAlchemy omite essas colunas do INSERT e o Postgres aplica o default. Validação de quais strings são aceitas fica inteiramente no código Python que decide o valor (nunca vem de input externo: `"criado"` é hardcoded no job de detecção, `"reconhecido"`/`"resolvido"` já são restritos pelo `Literal` de `AlertUpdate.status`). |
| **Destinatários: sem filtro explícito de `tenant_id` na query** (diferente do `PATCH /v1/alerts/{id}`) | `list_alert_recipient_emails` confia inteiramente na RLS da sessão já ativa — mesmo padrão já usado em `GET /v1/users` (`app/api/v1/users.py`, comentário "RLS restringe ao tenant da sessao"). O filtro explícito de `PATCH /v1/alerts/{id}` (Fase 3) existe porque ali o `alert_id` vem de input externo (URL) e pode apontar para outro tenant; aqui não há nenhum id externo envolvido — é uma consulta interna, no mesmo contexto de tenant que já criou/atualizou o alerta. |
| **`last_notification_status` via `SELECT DISTINCT ON` (Postgres)** | O projeto já usa recursos específicos do dialeto Postgres (`postgresql.UUID`, `FORCE ROW LEVEL SECURITY`) — `select(...).distinct(Notification.alert_id).order_by(Notification.alert_id, Notification.created_at.desc())` compila para `DISTINCT ON` no dialeto Postgres do SQLAlchemy, resolvendo "notificação mais recente por alerta" numa única query, sem N+1. |
| **Sem TLS/STARTTLS em `email_client.py`** | O design pede "SMTP genérico" sem especificar TLS — servidores de SMTP de desenvolvimento (ex. MailHog/smtp4dev) tipicamente não exigem. Adicionar TLS/STARTTLS configurável é YAGNI nesta fase; pode ser adicionado depois se um provedor real exigir. |
| **Assunto do e-mail construído inline no job de dispatch** (não em `email_client.py`) | É só um f-string com o nome da regra, sem lógica condicional — ao contrário do corpo (que varia por `event_type` e por isso ganha teste próprio em `build_email_body`, Task 7), o assunto não precisa de uma função/teste dedicados (YAGNI). |
| **`AlertOut.last_notification_status` default `None` no `PATCH /v1/alerts/{id}`** | O design só exige esse campo em `GET /v1/alerts`. No `PATCH`, a notificação daquele evento é enfileirada DEPOIS do `_to_out` (ou nem foi despachada ainda) — devolver `None` ali é correto e simples; nenhum teste desta fase exige outro valor no `PATCH`. |
| **`dispatch_pending_notifications_for_tenant` filtra `Notification.tenant_id == tenant_id` explicitamente, além da RLS** (achado de revisão, corrigido antes do build) | Mesmo padrão de defesa em profundidade de `evaluate_rule_for_tenant` (`app/jobs/detection_job.py`, Fase 3): como `tenant_id` vem de uma iteração programática sobre `list_active_tenant_ids()` (não do JWT da sessão autenticada), o filtro explícito evita depender só da RLS dentro de um job que define `app.current_tenant_id` manualmente a cada iteração — diferente de `GET /v1/alerts`, que confia só na RLS porque o tenant vem direto da sessão autenticada. |

---

## Convenções gerais

- Todo comando é executado a partir da raiz do repositório `/home/user/lordam-cybershield`, salvo indicação contrária.
- Testes de backend: `cd backend && pytest <path> -v`. Testes de frontend: `cd frontend && npm test -- <path>`.
- Cada Task termina com commit próprio (`git commit`), nunca commitar segredos reais.
- Nenhuma Task desta fase implementa canal webhook/Slack, lista de destinatários configurável por tenant, corpo de e-mail em HTML/template engine, notificação em qualquer mudança de alerta além de criado/reconhecido/resolvido, fila externa (Redis/RabbitMQ) ou retry infinito, tela dedicada de histórico de notificações, ou preferência de notificação por usuário (opt-out) — YAGNI explícito do design (seção final de `docs/plans/2026-12-30-fase4-notificacoes-design.md`).
- Pré-requisito de ambiente (já atendido, conforme o pedido): Postgres/OpenSearch rodando via `docker compose -f infra/docker-compose.yml up -d db opensearch` (ou `make up`), `.venv` do backend em `backend/.venv`, frontend com Vitest configurado.

---

## Milestone M1 — Tabela `notifications` (Postgres)

### Task 1: Modelo + migração `Notification` com RLS `FORCE`

**Files:**
- Create: `backend/app/models/notification.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/0019_notifications.py`
- Test: `backend/tests/integration/test_notification_model.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_notification_model.py
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_notification_roundtrip_and_isolation():
    from app.models.notification import Notification

    tid_a, tid_b = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as session:
        for tid, name in [(tid_a, "NotifA"), (tid_b, "NotifB")]:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
            session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
            await session.commit()

        now = datetime.now(timezone.utc)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        alert = Alert(tenant_id=tid_a, rule_name="auth.login_failed.burst", status="aberto",
                       event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        session.add(Notification(tenant_id=tid_a, alert_id=alert.id, recipient_email="admin@a.com",
                                   event_type="criado"))
        await session.commit()

        # tenant B nunca ve a notificacao do tenant A, mesmo com uma query sem filtro de tenant_id.
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_b)})
        rows = (await session.execute(select(Notification))).scalars().all()
        assert rows == []

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_a)})
        rows = (await session.execute(select(Notification))).scalars().all()
        assert len(rows) == 1
        assert rows[0].recipient_email == "admin@a.com"
        assert rows[0].event_type == "criado"
        assert rows[0].status == "pendente"
        assert rows[0].retry_count == 0
        assert rows[0].last_attempt_at is None
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_model.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.models.notification'`

**Step 3: Write minimal implementation**
```python
# backend/app/models/notification.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPKMixin


class Notification(Base, UUIDPKMixin):
    __tablename__ = "notifications"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    # server_default espelha o default da migracao (0019): sem ele aqui, o
    # SQLAlchemy ORM envia NULL explicito para esta coluna NOT NULL quando o
    # caller (enqueue_notification) nao define status manualmente -- mesmo
    # motivo documentado em app/models/alert.py sobre created_at.
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pendente")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
```

`backend/app/models/__init__.py` (adicionar ao final):
```python
from app.models.notification import Notification  # noqa: F401
```

```python
# backend/alembic/versions/0019_notifications.py
#
# Fase 4 (notificacoes de alertas por e-mail): fila de notificacoes,
# consumida pelo job de dispatch (app/jobs/notification_dispatch_job.py,
# Milestone seguinte). Mesmo padrao de RLS FORCE deny-by-default de toda
# tabela nova desde a Fase 1 (ver 0011_enable_rls.py e 0017_alerts.py).
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0019"
down_revision = "0018"


def upgrade():
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_email", sa.String(255), nullable=False),
        sa.Column("event_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pendente"),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_notifications_tenant_id", "notifications", ["tenant_id"])
    op.create_index("ix_notifications_alert_id", "notifications", ["alert_id"])
    # Hot-path do job de dispatch (a cada 2 minutos): notificacoes
    # pendentes/falhadas daquele tenant.
    op.create_index("ix_notifications_tenant_status", "notifications", ["tenant_id", "status"])

    op.execute("ALTER TABLE notifications ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_notifications ON notifications
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    # Sem DELETE: historico permanente, sem job de retencao especifico (YAGNI).
    op.execute("GRANT SELECT, INSERT, UPDATE ON notifications TO lordam_app")


def downgrade():
    op.execute("DROP POLICY IF EXISTS tenant_isolation_notifications ON notifications")
    op.execute("ALTER TABLE notifications NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE notifications DISABLE ROW LEVEL SECURITY")
    op.drop_table("notifications")
```

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_notification_model.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: tabela notifications com RLS FORCE deny-by-default"`

---

## Milestone M2 — Configuração SMTP / link do app

### Task 2: Settings SMTP/`APP_BASE_URL`

**Files:**
- Modify: `backend/app/config.py`
- Modify: `.env.example`
- Test: `backend/tests/unit/test_config.py`

**Step 1: Write the failing test**
Adicionar ao final de `backend/tests/unit/test_config.py`:
```python
def test_settings_has_smtp_and_app_base_url_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.smtp_host == "localhost"
        assert settings.smtp_port == 1025
        assert settings.smtp_from == "alerts@lordam.local"
        assert settings.app_base_url == "http://localhost:3000"
    finally:
        # Ver finally de test_settings_reads_env/test_settings_has_opensearch_defaults
        # acima: sem isso, o Settings cacheado com VAULT_MASTER_KEY="k"
        # (invalido) corrompe get_settings() para o resto do processo pytest.
        get_settings.cache_clear()
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_config.py::test_settings_has_smtp_and_app_base_url_defaults -v`
Expected: FAIL com `AttributeError: 'Settings' object has no attribute 'smtp_host'`

**Step 3: Write minimal implementation**
`backend/app/config.py` (adicionar à classe `Settings`, logo após `database_url_tenant_lookup`):
```python
    # SMTP generico para o envio de e-mails de notificacao de alertas (Fase
    # 4, ver app/services/email_client.py e
    # app/jobs/notification_dispatch_job.py). Defaults seguros (apontam para
    # um SMTP de desenvolvimento local, ex. MailHog) para nao quebrar
    # Settings() em ambientes/CI que ainda nao definem essas env vars --
    # diferente das roles de banco minimas acima, SMTP nunca e usado antes
    # de app.current_tenant_id estar setado, entao nao ha problema de "ovo e
    # galinha" aqui.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "alerts@lordam.local"
    # Usado para montar o link ${APP_BASE_URL}/alertas no corpo do e-mail de
    # notificacao (Fase 4) -- string simples, sem role de banco.
    app_base_url: str = "http://localhost:3000"
```

`.env.example` (adicionar ao final):
```
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=alerts@lordam.local
APP_BASE_URL=http://localhost:3000
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_config.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: configuracao SMTP generica e APP_BASE_URL para notificacoes"`

---

## Milestone M3 — Destinatários e enqueue

### Task 3: `list_alert_recipient_emails` — destinatários com `alerts.manage`

**Files:**
- Create: `backend/app/services/notification_service.py`
- Test: `backend/tests/integration/test_notification_service.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_notification_service.py
import uuid

import pytest
from sqlalchemy import select, text

from app.core.security import hash_password
from app.database import AsyncSessionLocal
from app.models.rbac import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


async def _create_user_with_role(session, tenant_id, role_name, email):
    role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
    user = User(tenant_id=tenant_id, email=email, password_hash=hash_password("Secret123!"))
    session.add(user)
    await session.flush()
    session.add(UserRole(tenant_id=tenant_id, user_id=user.id, role_id=role.id))
    await session.commit()
    return user


@pytest.mark.asyncio
async def test_list_alert_recipient_emails_includes_admin_and_analista_excludes_cliente():
    from app.services.notification_service import list_alert_recipient_emails

    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="NotifSvc", slug=f"notifsvc-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "administrador", "admin@notifsvc.com")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "analista", "analista@notifsvc.com")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "cliente", "cliente@notifsvc.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        emails = await list_alert_recipient_emails(session)

    assert set(emails) == {"admin@notifsvc.com", "analista@notifsvc.com"}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_service.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.services.notification_service'`

**Step 3: Write minimal implementation**
```python
# backend/app/services/notification_service.py
#
# Fase 4: resolve os destinatarios de notificacao de um alerta (mesmos
# papeis com "alerts.manage", ver app/core/rbac.py) e enfileira uma
# Notification por destinatario. Sem role de banco nova: ao contrario dos
# lookups das Fases 2/3, sempre roda dentro de uma sessao que JA esta no
# contexto de tenant certo (ver Premissa no cabecalho do plano) -- RLS
# restringe normalmente, mesmo padrao de GET /v1/users.
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.notification import Notification
from app.models.rbac import Role
from app.models.user import User
from app.models.user_role import UserRole

_RECIPIENT_ROLES = ("administrador", "analista")


async def list_alert_recipient_emails(session: AsyncSession) -> list[str]:
    rows = (await session.execute(
        select(User.email)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name.in_(_RECIPIENT_ROLES))
        .distinct()
    )).scalars().all()
    return list(rows)


async def enqueue_notification(session: AsyncSession, *, alert: Alert, event_type: str) -> list[Notification]:
    emails = await list_alert_recipient_emails(session)
    notifications = [
        Notification(tenant_id=alert.tenant_id, alert_id=alert.id, recipient_email=email, event_type=event_type)
        for email in emails
    ]
    session.add_all(notifications)
    await session.flush()
    return notifications
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_service.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: list_alert_recipient_emails resolve destinatarios com alerts.manage"`

---

### Task 4: `enqueue_notification` — uma linha por destinatário

**Files:**
- Modify: `backend/tests/integration/test_notification_service.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_notification_service.py`:
```python
@pytest.mark.asyncio
async def test_enqueue_notification_creates_one_row_per_recipient():
    from datetime import datetime, timezone

    from app.models.alert import Alert
    from app.models.notification import Notification
    from app.services.notification_service import enqueue_notification

    tid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="NotifSvc2", slug=f"notifsvc2-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "administrador", "admin@notifsvc2.com")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_user_with_role(session, tid, "analista", "analista@notifsvc2.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = Alert(tenant_id=tid, rule_name="auth.login_failed.burst", status="aberto", event_count=5,
                      window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()

        notifications = await enqueue_notification(session, alert=alert, event_type="criado")
        await session.commit()

        assert len(notifications) == 2
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Notification).where(Notification.alert_id == alert.id))).scalars().all()
        assert len(rows) == 2
        assert {r.recipient_email for r in rows} == {"admin@notifsvc2.com", "analista@notifsvc2.com"}
        assert all(r.event_type == "criado" and r.status == "pendente" for r in rows)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_service.py::test_enqueue_notification_creates_one_row_per_recipient -v`
Expected: Na verdade este teste já deve passar com a implementação da Task 3 (`enqueue_notification` já foi escrita junto) — rode para **confirmar** que passa, sem alterar código nesta Task.

**Step 3: Write minimal implementation**
N/A — comportamento já implementado na Task 3. Esta Task existe para registrar o teste de aceite explícito do enqueue (a Task 3 testou só a resolução de destinatários).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_service.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: enqueue_notification cria uma Notification por destinatario"`

---

## Milestone M4 — Enqueue nos dois pontos de gatilho

### Task 5: Enqueue na criação de um novo alerta (job de detecção)

**Files:**
- Modify: `backend/app/jobs/detection_job.py`
- Modify: `backend/tests/integration/test_detection_job.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_detection_job.py`:
```python
async def _create_recipient(session, tenant_id, role_name, email):
    from sqlalchemy import select as _select
    from app.core.security import hash_password
    from app.models.rbac import Role
    from app.models.user import User
    from app.models.user_role import UserRole

    role = (await session.execute(_select(Role).where(Role.name == role_name))).scalar_one()
    user = User(tenant_id=tenant_id, email=email, password_hash=hash_password("Secret123!"))
    session.add(user)
    await session.flush()
    session.add(UserRole(tenant_id=tenant_id, user_id=user.id, role_id=role.id))
    await session.commit()


@pytest.mark.asyncio
async def test_creates_notification_when_new_alert_is_created():
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.notification import Notification

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "DetNotif1")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_recipient(session, tid, "administrador", "admin@detnotif1.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Notification).where(Notification.alert_id == alert.id))).scalars().all()
        assert len(rows) == 1
        assert rows[0].recipient_email == "admin@detnotif1.com"
        assert rows[0].event_type == "criado"


@pytest.mark.asyncio
async def test_does_not_enqueue_notification_on_dedup_update():
    from app.jobs.detection_job import evaluate_rule_for_tenant
    from app.models.notification import Notification

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "DetNotif2")
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _create_recipient(session, tid, "administrador", "admin@detnotif2.com")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 5)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        first = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await _insert_events(session, str(tid), "auth.login_failed", 2)  # total agora 7, mesmo alerta aberto
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        second = await evaluate_rule_for_tenant(session, tenant_id=str(tid), rule=_RULE)
        await session.commit()

        assert second.id == first.id
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        rows = (await session.execute(select(Notification).where(Notification.alert_id == first.id))).scalars().all()
        assert len(rows) == 1  # nao duplicou na atualizacao de dedup
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_detection_job.py -k "creates_notification_when_new_alert_is_created or does_not_enqueue_notification_on_dedup_update" -v`
Expected: FAIL (`len(rows) == 0` — nenhuma `Notification` é criada ainda)

**Step 3: Write minimal implementation**
`backend/app/jobs/detection_job.py` (ajustar import do topo e o branch de criação):
```python
from app.services.notification_service import enqueue_notification
```
```python
    alert = Alert(
        tenant_id=tenant_id, rule_name=rule.rule_name, status="aberto", event_count=count,
        window_minutes=rule.window_minutes, first_seen=now, last_seen=now,
    )
    session.add(alert)
    await session.flush()
    await enqueue_notification(session, alert=alert, event_type="criado")
    return alert
```
(o branch `if existing is not None:` logo acima, que atualiza `event_count`/`last_seen` na dedup, **não** muda — é exatamente por isso que o segundo teste passa sem enqueue extra.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_detection_job.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: enqueue de notificacao na criacao de um novo alerta"`

---

### Task 6: Enqueue na mudança real de status (`PATCH /v1/alerts/{id}`)

**Files:**
- Modify: `backend/app/api/v1/alerts.py`
- Modify: `backend/tests/integration/test_alerts_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_alerts_endpoint.py`:
```python
@pytest.mark.asyncio
async def test_patch_enqueues_notification_when_status_actually_changes(client_tenant_a, tenant_a):
    from sqlalchemy import select as _select
    from app.models.notification import Notification

    alert_id = await _insert_alert(tenant_a.id)

    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 200

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        rows = (await session.execute(
            _select(Notification).where(Notification.alert_id == uuid.UUID(alert_id))
        )).scalars().all()
    assert len(rows) == 1
    assert rows[0].event_type == "reconhecido"


@pytest.mark.asyncio
async def test_patch_does_not_enqueue_notification_when_status_does_not_change(client_tenant_a, tenant_a):
    from sqlalchemy import select as _select
    from app.models.notification import Notification

    alert_id = await _insert_alert(tenant_a.id, status="reconhecido")

    resp = client_tenant_a.patch(f"/v1/alerts/{alert_id}", json={"status": "reconhecido"})
    assert resp.status_code == 200

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        rows = (await session.execute(
            _select(Notification).where(Notification.alert_id == uuid.UUID(alert_id))
        )).scalars().all()
    assert len(rows) == 0
```
(Adicionar `import uuid` ao topo do arquivo, junto dos demais imports.)

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -k patch_enqueues_notification -v`
Expected: FAIL (`len(rows) == 0` no primeiro teste — nenhuma `Notification` é criada ainda)

**Step 3: Write minimal implementation**
`backend/app/api/v1/alerts.py` (ajustar import do topo e o corpo de `update_alert`):
```python
from app.services.notification_service import enqueue_notification
```
```python
@router.patch("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: str, payload: AlertUpdate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    require_permission("alerts.manage")(user)
    alert = (await db.execute(
        select(Alert).where(Alert.id == alert_id, Alert.tenant_id == user["tenant_id"])
    )).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="alerta nao encontrado")

    status_changed = alert.status != payload.status
    alert.status = payload.status
    if payload.status == "resolvido":
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by = user["user_id"]
    if status_changed:
        # event_type == novo status ("reconhecido"/"resolvido") -- ver
        # design, secao "Fluxo de disparo". Sem mudanca real de status, sem
        # enqueue (ex.: PATCH repetido com o mesmo status).
        await enqueue_notification(db, alert=alert, event_type=payload.status)
    await db.flush()
    return _to_out(alert)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: enqueue de notificacao so quando PATCH muda o status de fato"`

---

## Milestone M5 — Conteúdo e envio do e-mail

### Task 7: `build_email_body` — corpo em texto simples por `event_type`

**Files:**
- Create: `backend/app/services/email_client.py`
- Test: `backend/tests/unit/test_email_client.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_email_client.py
from app.config import get_settings


def _set_base_settings(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")


def test_build_email_body_includes_tenant_rule_and_link(monkeypatch):
    from app.services.email_client import build_email_body

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("APP_BASE_URL", "https://app.example.com")
    get_settings.cache_clear()
    try:
        body = build_email_body(tenant_name="Acme", rule_name="auth.login_failed.burst", event_type="criado")
        assert "Acme" in body
        assert "auth.login_failed.burst" in body
        assert "https://app.example.com/alertas" in body
    finally:
        get_settings.cache_clear()


def test_build_email_body_text_differs_per_event_type(monkeypatch):
    from app.services.email_client import build_email_body

    _set_base_settings(monkeypatch)
    get_settings.cache_clear()
    try:
        criado = build_email_body(tenant_name="Acme", rule_name="r", event_type="criado")
        reconhecido = build_email_body(tenant_name="Acme", rule_name="r", event_type="reconhecido")
        resolvido = build_email_body(tenant_name="Acme", rule_name="r", event_type="resolvido")
        assert len({criado, reconhecido, resolvido}) == 3
    finally:
        get_settings.cache_clear()
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_email_client.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.services.email_client'`

**Step 3: Write minimal implementation**
```python
# backend/app/services/email_client.py
#
# Fase 4: conteudo e envio de e-mail de notificacao de alertas, via SMTP
# generico (smtplib, stdlib -- nenhuma dependencia nova). Sem HTML/template
# engine (texto simples, YAGNI do design) e sem TLS/STARTTLS (ver Premissa
# no cabecalho do plano de implementacao).
import smtplib
from email.message import EmailMessage

from app.config import get_settings

_EVENT_TEXT = {
    "criado": "foi criado",
    "reconhecido": "foi reconhecido",
    "resolvido": "foi resolvido",
}


def build_email_body(*, tenant_name: str, rule_name: str, event_type: str) -> str:
    settings = get_settings()
    action = _EVENT_TEXT.get(event_type, event_type)
    return (
        f"O alerta da regra '{rule_name}' no tenant {tenant_name} {action}.\n\n"
        f"Acesse {settings.app_base_url}/alertas para mais detalhes."
    )


def send_email(*, to: str, subject: str, body: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_email_client.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: build_email_body com texto simples por event_type"`

---

### Task 8: `send_email` via SMTP genérico (mockado)

**Files:**
- Modify: `backend/tests/unit/test_email_client.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/unit/test_email_client.py`:
```python
def test_send_email_uses_configured_smtp_host_and_sends_message(monkeypatch):
    from unittest.mock import MagicMock

    import app.services.email_client as mod

    _set_base_settings(monkeypatch)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "2525")
    monkeypatch.setenv("SMTP_USER", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-pass")
    monkeypatch.setenv("SMTP_FROM", "alerts@lordam.local")
    get_settings.cache_clear()

    smtp_instance = MagicMock()
    smtp_instance.__enter__.return_value = smtp_instance
    smtp_cls = MagicMock(return_value=smtp_instance)
    monkeypatch.setattr(mod.smtplib, "SMTP", smtp_cls)

    try:
        mod.send_email(to="dest@example.com", subject="Assunto", body="Corpo")

        smtp_cls.assert_called_once_with("smtp.example.com", 2525, timeout=10)
        smtp_instance.login.assert_called_once_with("smtp-user", "smtp-pass")
        smtp_instance.send_message.assert_called_once()
        sent_msg = smtp_instance.send_message.call_args[0][0]
        assert sent_msg["To"] == "dest@example.com"
        assert sent_msg["From"] == "alerts@lordam.local"
        assert sent_msg["Subject"] == "Assunto"
    finally:
        get_settings.cache_clear()
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_email_client.py::test_send_email_uses_configured_smtp_host_and_sends_message -v`
Expected: Na verdade este teste já deve passar com a implementação da Task 7 (`send_email` já foi escrita junto) — rode para **confirmar** que passa, sem alterar código nesta Task.

**Step 3: Write minimal implementation**
N/A — comportamento já implementado na Task 7. Esta Task existe para registrar o teste de aceite explícito do envio via SMTP mockado (a Task 7 testou só a construção do corpo).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_email_client.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: send_email usa host/porta/credenciais configurados via SMTP generico"`

---

## Milestone M6 — Job de dispatch com retry

### Task 9: `dispatch_pending_notifications_for_tenant` — sucesso marca `"enviado"`

**Files:**
- Create: `backend/app/jobs/notification_dispatch_job.py`
- Test: `backend/tests/integration/test_notification_dispatch_job.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_notification_dispatch_job.py
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from sqlalchemy import select, text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification
from app.models.tenant import Tenant


async def _create_tenant(session, name="NotifDisp"):
    tid = uuid.uuid4()
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
    session.add(Tenant(id=tid, name=name, slug=f"{name.lower()}-{tid}"))
    await session.commit()
    return tid


async def _create_alert(session, tenant_id, rule_name="auth.login_failed.burst"):
    now = datetime.now(timezone.utc)
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
    alert = Alert(tenant_id=tenant_id, rule_name=rule_name, status="aberto", event_count=5,
                  window_minutes=10, first_seen=now, last_seen=now)
    session.add(alert)
    await session.commit()
    return alert.id


async def _create_notification(session, tenant_id, alert_id, *, status="pendente", retry_count=0,
                                 last_attempt_at=None, event_type="criado"):
    await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
    notif = Notification(tenant_id=tenant_id, alert_id=alert_id, recipient_email="dest@example.com",
                          event_type=event_type, status=status, retry_count=retry_count,
                          last_attempt_at=last_attempt_at)
    session.add(notif)
    await session.commit()
    return notif.id


@pytest.mark.asyncio
async def test_dispatch_marks_notification_as_sent_on_success(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp1")
        alert_id = await _create_alert(session, tid)
        notif_id = await _create_notification(session, tid, alert_id)

        send_mock = Mock()
        monkeypatch.setattr(mod, "send_email", send_mock)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        send_mock.assert_called_once()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.status == "enviado"
        assert row.last_attempt_at is not None
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.jobs.notification_dispatch_job'`

**Step 3: Write minimal implementation**
```python
# backend/app/jobs/notification_dispatch_job.py
#
# Fase 4: varre notifications pendentes/falhadas por tenant e tenta
# enviar via SMTP, com ate 3 tentativas e 5 minutos de intervalo minimo
# entre tentativas (ver design, secao "Fluxo de disparo e job de retry").
# Mesmo padrao APScheduler/list_active_tenant_ids() dos jobs de
# deteccao/retencao (Fases 2/3).
import logging
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.notification import Notification
from app.models.tenant import Tenant
from app.services.email_client import build_email_body, send_email
from app.services.tenant_lookup_service import list_active_tenant_ids

logger = logging.getLogger("lordam.notifications")

_RETRYABLE_STATUSES = ("pendente", "falhou")
_MAX_ATTEMPTS = 3
_MIN_RETRY_INTERVAL_MINUTES = 5


def _is_due(notification: Notification, *, now: datetime) -> bool:
    if notification.last_attempt_at is None:
        return True
    elapsed_minutes = (now - notification.last_attempt_at).total_seconds() / 60
    return elapsed_minutes >= _MIN_RETRY_INTERVAL_MINUTES


async def dispatch_pending_notifications_for_tenant(session: AsyncSession, *, tenant_id: str) -> int:
    now = datetime.now(timezone.utc)
    rows = (await session.execute(
        select(Notification, Alert.rule_name, Tenant.name)
        .join(Alert, Alert.id == Notification.alert_id)
        .join(Tenant, Tenant.id == Notification.tenant_id)
        .where(
            Notification.tenant_id == tenant_id,  # defesa em profundidade, alem da RLS -- mesmo padrao
            # de evaluate_rule_for_tenant (app/jobs/detection_job.py), que filtra
            # explicitamente por tenant_id porque o parametro vem de uma iteracao
            # programatica sobre list_active_tenant_ids(), nao do JWT da sessao
            # autenticada (diferente de GET /v1/alerts, que confia soh na RLS).
            Notification.status.in_(_RETRYABLE_STATUSES),
            Notification.retry_count < _MAX_ATTEMPTS,
        )
    )).all()

    sent = 0
    for notification, rule_name, tenant_name in rows:
        if not _is_due(notification, now=now):
            continue
        try:
            body = build_email_body(tenant_name=tenant_name, rule_name=rule_name, event_type=notification.event_type)
            send_email(to=notification.recipient_email, subject=f"[LORDAM CyberShield] Alerta {rule_name}", body=body)
            notification.status = "enviado"
            sent += 1
        except Exception:
            logger.exception("falha ao enviar notificacao %s", notification.id)
            notification.retry_count += 1
            notification.status = "falhou_definitivo" if notification.retry_count >= _MAX_ATTEMPTS else "falhou"
        notification.last_attempt_at = now
        await session.flush()
    return sent
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: dispatch_pending_notifications_for_tenant envia e marca enviado"`

---

### Task 10: Falha de envio incrementa `retry_count` e marca `"falhou"`

**Files:**
- Modify: `backend/tests/integration/test_notification_dispatch_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_dispatch_increments_retry_and_marks_falhou_on_failure(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp2")
        alert_id = await _create_alert(session, tid)
        notif_id = await _create_notification(session, tid, alert_id)

        def _boom(**kwargs):
            raise RuntimeError("smtp indisponivel")
        monkeypatch.setattr(mod, "send_email", _boom)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.status == "falhou"
        assert row.retry_count == 1
        assert row.last_attempt_at is not None
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py::test_dispatch_increments_retry_and_marks_falhou_on_failure -v`
Expected: Na verdade este teste já deve passar com a implementação da Task 9 (o branch `except` já cobre isso) — rode para **confirmar** que passa, sem alterar código nesta Task.

**Step 3: Write minimal implementation**
N/A — comportamento já coberto pela Task 9.

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: falha de envio incrementa retry_count e marca falhou"`

---

### Task 11: Terceira falha marca `"falhou_definitivo"` e para de tentar

**Files:**
- Modify: `backend/tests/integration/test_notification_dispatch_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_dispatch_marks_falhou_definitivo_after_third_failure(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp3")
        alert_id = await _create_alert(session, tid)
        past = datetime.now(timezone.utc) - timedelta(minutes=10)
        notif_id = await _create_notification(session, tid, alert_id, status="falhou", retry_count=2,
                                                last_attempt_at=past)

        def _boom(**kwargs):
            raise RuntimeError("smtp indisponivel")
        monkeypatch.setattr(mod, "send_email", _boom)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.status == "falhou_definitivo"
        assert row.retry_count == 3

        # Nova rodada do job: a notificacao falhou_definitivo nunca mais e
        # tentada (retry_count < 3 ja a exclui da query).
        send_mock_2 = Mock()
        monkeypatch.setattr(mod, "send_email", send_mock_2)
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        send_mock_2.assert_not_called()
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py::test_dispatch_marks_falhou_definitivo_after_third_failure -v`
Expected: Na verdade este teste já deve passar com a implementação da Task 9 (`retry_count >= _MAX_ATTEMPTS` já cobre a transição, e o filtro `retry_count < _MAX_ATTEMPTS` da query já exclui notificações `falhou_definitivo` de rodadas futuras) — rode para **confirmar** que passa, sem alterar código nesta Task.

**Step 3: Write minimal implementation**
N/A — comportamento já coberto pela Task 9.

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: terceira falha marca falhou_definitivo e para o retry"`

---

### Task 12: Respeita a janela mínima de 5 minutos entre tentativas

**Files:**
- Modify: `backend/tests/integration/test_notification_dispatch_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_dispatch_skips_notification_retried_too_recently(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid = await _create_tenant(session, "NotifDisp4")
        alert_id = await _create_alert(session, tid)
        recent = datetime.now(timezone.utc) - timedelta(minutes=1)
        notif_id = await _create_notification(session, tid, alert_id, status="falhou", retry_count=1,
                                                last_attempt_at=recent)

        send_mock = Mock()
        monkeypatch.setattr(mod, "send_email", send_mock)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        await mod.dispatch_pending_notifications_for_tenant(session, tenant_id=str(tid))
        await session.commit()

        send_mock.assert_not_called()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        row = (await session.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert row.retry_count == 1  # inalterado -- ainda dentro da janela de 5 minutos
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py::test_dispatch_skips_notification_retried_too_recently -v`
Expected: Na verdade este teste já deve passar com a implementação da Task 9 (`_is_due` já filtra por isso) — rode para **confirmar** que passa, sem alterar código nesta Task.

**Step 3: Write minimal implementation**
N/A — comportamento já coberto pela Task 9.

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: notificacao recem-tentada nao e reprocessada antes de 5 minutos"`

---

### Task 13: `run_notification_dispatch_for_all_tenants` — descoberta de tenants + resiliência

**Files:**
- Modify: `backend/app/jobs/notification_dispatch_job.py`
- Modify: `backend/tests/integration/test_notification_dispatch_job.py`

**Step 1: Write the failing test**
Adicionar:
```python
@pytest.mark.asyncio
async def test_run_notification_dispatch_for_all_tenants_continues_after_one_tenant_fails(monkeypatch):
    import app.jobs.notification_dispatch_job as mod

    async with AsyncSessionLocal() as session:
        tid_fail = await _create_tenant(session, "NotifAllFail")
        tid_ok = await _create_tenant(session, "NotifAllOk")
        alert_fail = await _create_alert(session, tid_fail)
        alert_ok = await _create_alert(session, tid_ok)
        notif_fail_id = await _create_notification(session, tid_fail, alert_fail)
        notif_ok_id = await _create_notification(session, tid_ok, alert_ok)

    monkeypatch.setattr(mod, "send_email", Mock())

    original = mod.dispatch_pending_notifications_for_tenant

    async def _boom(session, *, tenant_id):
        if tenant_id == str(tid_fail):
            raise RuntimeError("falha simulada")
        return await original(session, tenant_id=tenant_id)

    monkeypatch.setattr(mod, "dispatch_pending_notifications_for_tenant", _boom)

    async with AsyncSessionLocal() as session:
        await mod.run_notification_dispatch_for_all_tenants(session)

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid_ok)})
        row_ok = (await session.execute(select(Notification).where(Notification.id == notif_ok_id))).scalar_one()
        assert row_ok.status == "enviado"
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -k run_notification_dispatch_for_all_tenants -v`
Expected: FAIL com `ImportError: cannot import name 'run_notification_dispatch_for_all_tenants'`

**Step 3: Write minimal implementation**
Adicionar ao final de `backend/app/jobs/notification_dispatch_job.py`:
```python
async def run_notification_dispatch_for_all_tenants(session: AsyncSession) -> int:
    processed = 0
    for tenant_id in await list_active_tenant_ids():
        try:
            await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
            processed += await dispatch_pending_notifications_for_tenant(session, tenant_id=tenant_id)
            await session.commit()
        except Exception:
            logger.exception("falha ao processar notificacoes para tenant %s", tenant_id)
            await session.rollback()
    return processed
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_notification_dispatch_job.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: run_notification_dispatch_for_all_tenants descobre tenants ativos e e resiliente por tenant"`

---

## Milestone M7 — Agendamento

### Task 14: Agendamento no scheduler (a cada 2 minutos)

**Files:**
- Modify: `backend/app/jobs/scheduler.py`
- Test: `backend/tests/unit/test_notification_dispatch_scheduler.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_notification_dispatch_scheduler.py
from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_notification_dispatch_job():
    start_scheduler()
    try:
        job = scheduler.get_job("notification_dispatch")
        assert job is not None
    finally:
        scheduler.shutdown(wait=False)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_notification_dispatch_scheduler.py -v`
Expected: FAIL (`job is None` — job ainda não registrado)

**Step 3: Write minimal implementation**
`backend/app/jobs/scheduler.py`:
```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import AsyncSessionLocal
from app.jobs.detection_job import run_detection_for_all_tenants
from app.jobs.notification_dispatch_job import run_notification_dispatch_for_all_tenants
from app.jobs.retention_job import run_retention_for_all_tenants

scheduler = AsyncIOScheduler()


async def _run_retention_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_retention_for_all_tenants(session)


async def _run_detection_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_detection_for_all_tenants(session)


async def _run_notification_dispatch_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_notification_dispatch_for_all_tenants(session)


def start_scheduler() -> None:
    if not scheduler.get_job("security_events_retention"):
        scheduler.add_job(_run_retention_job, "cron", hour=4, id="security_events_retention")
    if not scheduler.get_job("detection_rules_evaluation"):
        scheduler.add_job(_run_detection_job, "interval", minutes=1, id="detection_rules_evaluation")
    if not scheduler.get_job("notification_dispatch"):
        scheduler.add_job(_run_notification_dispatch_job, "interval", minutes=2, id="notification_dispatch")
    if not scheduler.running:
        scheduler.start()
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_notification_dispatch_scheduler.py tests/unit/test_detection_scheduler.py tests/unit/test_retention_scheduler.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: agenda job de dispatch de notificacoes a cada 2 minutos"`

---

## Milestone M8 — `last_notification_status` em `GET /v1/alerts`

### Task 15: `AlertOut.last_notification_status` via notificação mais recente

**Files:**
- Modify: `backend/app/schemas/alert.py`
- Modify: `backend/app/api/v1/alerts.py`
- Modify: `backend/tests/integration/test_alerts_endpoint.py`

**Step 1: Write the failing test**
Adicionar a `backend/tests/integration/test_alerts_endpoint.py`:
```python
@pytest.mark.asyncio
async def test_list_alerts_includes_most_recent_notification_status(client_tenant_a, tenant_a):
    from datetime import timedelta
    from app.models.notification import Notification

    alert_id = await _insert_alert(tenant_a.id)
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        session.add(Notification(tenant_id=tenant_a.id, alert_id=uuid.UUID(alert_id), recipient_email="a@a.com",
                                   event_type="criado", status="pendente", created_at=now - timedelta(minutes=5)))
        await session.commit()
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        session.add(Notification(tenant_id=tenant_a.id, alert_id=uuid.UUID(alert_id), recipient_email="a@a.com",
                                   event_type="criado", status="enviado", created_at=now))
        await session.commit()

    resp = client_tenant_a.get("/v1/alerts")
    body = resp.json()
    alert = next(a for a in body["items"] if a["id"] == alert_id)
    assert alert["last_notification_status"] == "enviado"


@pytest.mark.asyncio
async def test_list_alerts_last_notification_status_is_null_without_notifications(client_tenant_a, tenant_a):
    alert_id = await _insert_alert(tenant_a.id)
    resp = client_tenant_a.get("/v1/alerts")
    body = resp.json()
    alert = next(a for a in body["items"] if a["id"] == alert_id)
    assert alert["last_notification_status"] is None
```
(Adicionar `import uuid` ao topo do arquivo, se ainda não presente pela Task 6.)

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -k last_notification_status -v`
Expected: FAIL com `KeyError: 'last_notification_status'` (campo ainda não existe em `AlertOut`)

**Step 3: Write minimal implementation**
`backend/app/schemas/alert.py` (adicionar campo a `AlertOut`):
```python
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
    last_notification_status: str | None = None
```

`backend/app/api/v1/alerts.py` (ajustar import do topo, `_to_out`, adicionar `_latest_notification_status_by_alert` e atualizar `list_alerts`):
```python
from app.models.notification import Notification
```
```python
def _to_out(a: Alert, *, last_notification_status: str | None = None) -> AlertOut:
    return AlertOut(
        id=str(a.id), rule_name=a.rule_name, status=a.status, event_count=a.event_count,
        window_minutes=a.window_minutes, first_seen=a.first_seen, last_seen=a.last_seen,
        created_at=a.created_at, resolved_at=a.resolved_at,
        resolved_by=str(a.resolved_by) if a.resolved_by else None,
        last_notification_status=last_notification_status,
    )


async def _latest_notification_status_by_alert(db: AsyncSession, *, alert_ids: list) -> dict:
    if not alert_ids:
        return {}
    rows = (await db.execute(
        select(Notification.alert_id, Notification.status)
        .where(Notification.alert_id.in_(alert_ids))
        .distinct(Notification.alert_id)
        .order_by(Notification.alert_id, Notification.created_at.desc())
    )).all()
    return {r[0]: r[1] for r in rows}


@router.get("", response_model=AlertsResponse)
async def list_alerts(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("audit.read")(user)
    rows = (await db.execute(select(Alert).order_by(Alert.last_seen.desc()))).scalars().all()  # RLS restringe ao tenant da sessao
    status_by_alert = await _latest_notification_status_by_alert(db, alert_ids=[a.id for a in rows])
    return AlertsResponse(
        items=[_to_out(a, last_notification_status=status_by_alert.get(a.id)) for a in rows],
        total=len(rows),
    )
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_alerts_endpoint.py -v`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: GET /v1/alerts expoe last_notification_status via DISTINCT ON"`

---

## Milestone M9 — Isolamento multi-tenant (bloqueante)

### Task 16: RLS deny-by-default em `notifications`

**Files:**
- Test: `backend/tests/isolation/test_notifications_rls_deny_by_default.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_notifications_rls_deny_by_default.py
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification
from app.models.tenant import Tenant


@pytest.mark.asyncio
async def test_no_notifications_visible_without_tenant_context():
    tid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        session.add(Tenant(id=tid, name="NotifRls", slug=f"notifrls-{tid}"))
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        alert = Alert(tenant_id=tid, rule_name="auth.login_failed.burst", status="aberto",
                       event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        session.add(Notification(tenant_id=tid, alert_id=alert.id, recipient_email="a@a.com", event_type="criado"))
        await session.commit()

    async with AsyncSessionLocal() as session:
        # Nenhum set_config nesta sessao nova.
        result = await session.execute(text("SELECT count(*) FROM notifications"))
        assert result.scalar() == 0


@pytest.mark.asyncio
async def test_app_role_cannot_disable_rls_on_notifications():
    async with AsyncSessionLocal() as session:
        with pytest.raises(Exception):
            await session.execute(text("ALTER TABLE notifications DISABLE ROW LEVEL SECURITY"))
```
Este teste já passa assim que a Task 1 (migração `0019`) estiver aplicada — esta Task existe para registrar o requisito explícito do design ("Isolamento... bloqueante... RLS deny-by-default na tabela `notifications`") como teste próprio e nomeado.

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_notifications_rls_deny_by_default.py -v`
Expected: Se a Task 1 já foi aplicada, este teste já passa (nada a corrigir); rode mesmo assim para confirmar.

**Step 3: Write minimal implementation**
N/A — comportamento já garantido pela migração `0019` (Task 1).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_notifications_rls_deny_by_default.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento bloqueante -- RLS deny-by-default em notifications"`

---

### Task 17: Isolamento via API — tenant A nunca vê `last_notification_status`/notificações de tenant B

**Files:**
- Test: `backend/tests/isolation/test_notifications_cross_tenant.py`

**Step 1: Write the failing test**
```python
# backend/tests/isolation/test_notifications_cross_tenant.py
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.models.alert import Alert
from app.models.notification import Notification


async def _insert_alert_with_notification(tenant_id, *, status="enviado"):
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_id)})
        alert = Alert(tenant_id=tenant_id, rule_name="auth.login_failed.burst", status="aberto",
                      event_count=5, window_minutes=10, first_seen=now, last_seen=now)
        session.add(alert)
        await session.flush()
        session.add(Notification(tenant_id=tenant_id, alert_id=alert.id, recipient_email="x@x.com",
                                   event_type="criado", status=status))
        await session.commit()
        return str(alert.id)


@pytest.mark.asyncio
async def test_tenant_a_never_sees_tenant_bs_alert_or_notification_status(client_tenant_a, client_tenant_b,
                                                                            tenant_a, tenant_b):
    await _insert_alert_with_notification(tenant_a.id, status="falhou")
    alert_id_b = await _insert_alert_with_notification(tenant_b.id, status="enviado")

    body_a = client_tenant_a.get("/v1/alerts").json()
    assert all(a["id"] != alert_id_b for a in body_a["items"])


@pytest.mark.asyncio
async def test_tenant_a_db_query_never_returns_tenant_bs_notifications(client_tenant_a, tenant_a, tenant_b):
    from sqlalchemy import select
    await _insert_alert_with_notification(tenant_b.id, status="enviado")

    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tenant_a.id)})
        rows = (await session.execute(select(Notification))).scalars().all()
    assert all(r.tenant_id != tenant_b.id for r in rows)
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/isolation/test_notifications_cross_tenant.py -v`
Expected: Se as Tasks 15/16 já foram aplicadas, este teste já passa; rode mesmo assim para confirmar (é a suíte bloqueante de isolamento, deve rodar verde antes de qualquer merge).

**Step 3: Write minimal implementation**
N/A — comportamento já garantido pelas Tasks 1/15 (RLS + `_latest_notification_status_by_alert` dentro do contexto de tenant da sessão).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_notifications_cross_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento bloqueante -- notifications e last_notification_status nunca vazam entre tenants"`

---

## Milestone M10 — Frontend: badge de notificação em `/alertas`

### Task 18: Coluna "Notificação" na tabela de `/alertas`

**Files:**
- Modify: `frontend/app/alertas/page.tsx`
- Modify: `frontend/app/alertas/page.test.tsx`

**Step 1: Write the failing test**
Adicionar a `frontend/app/alertas/page.test.tsx`:
```typescript
test("shows the notification status badge when last_notification_status is present", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => ({
        items: [
          { id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
            window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z",
            resolved_at: null, last_notification_status: "falhou_definitivo" },
        ],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/falhou definitivo/i)).toBeInTheDocument());
});

test("renders no notification badge when last_notification_status is null", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => ({
        items: [
          { id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
            window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z",
            resolved_at: null, last_notification_status: null },
        ],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/auth\.login_failed\.burst/i)).toBeInTheDocument());
  expect(screen.queryByText(/pendente|enviado|falhou/i)).not.toBeInTheDocument();
});
```

**Step 2: Run test to verify it fails**
Run: `cd frontend && npm test -- app/alertas/page.test.tsx`
Expected: FAIL (coluna/badge de notificação ainda não existe — `getByText(/falhou definitivo/i)` nunca aparece)

**Step 3: Write minimal implementation**
`frontend/app/alertas/page.tsx` — ajustes pontuais no arquivo já existente:

1. Adicionar o campo ao tipo `AlertItem`:
```typescript
type AlertItem = {
  id: string;
  rule_name: string;
  status: string;
  event_count: number;
  window_minutes: number;
  first_seen: string;
  last_seen: string;
  resolved_at: string | null;
  last_notification_status: string | null;
};
```

2. Adicionar o mapa de rótulos e a função de classe do badge, logo após `statusBadgeClass`:
```typescript
const NOTIFICATION_STATUS_LABEL: Record<string, string> = {
  pendente: "Pendente",
  enviado: "Enviado",
  falhou: "Falhou",
  falhou_definitivo: "Falhou definitivo",
};

function notificationBadgeClass(status: string) {
  if (status === "enviado") return "bg-accent-50 text-accent-700";
  if (status === "falhou" || status === "falhou_definitivo") return "bg-danger-50 text-danger-700";
  return "bg-surface-muted text-ink-600";
}
```

3. Adicionar a nova coluna no cabeçalho da tabela, logo após "Última ocorrência":
```tsx
                <th className="px-4 py-3 font-medium">Última ocorrência</th>
                <th className="px-4 py-3 font-medium">Notificação</th>
                <th className="px-4 py-3 font-medium">Ações</th>
```
(`colSpan` das linhas de "Carregando..."/"Nenhum alerta..." passa de `5` para `6`.)

4. Adicionar a célula correspondente no corpo da tabela, logo após a célula de "Última ocorrência":
```tsx
                    <td className="px-4 py-3 text-ink-700">
                      {new Date(alert.last_seen).toLocaleString("pt-BR")}
                    </td>
                    <td className="px-4 py-3">
                      {alert.last_notification_status && (
                        <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${notificationBadgeClass(alert.last_notification_status)}`}>
                          {NOTIFICATION_STATUS_LABEL[alert.last_notification_status] ?? alert.last_notification_status}
                        </span>
                      )}
                    </td>
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm test -- app/alertas/page.test.tsx`
Expected: PASS (todos os testes do arquivo)

**Step 5: Commit**
`git commit -m "feat: badge de status de notificacao na pagina /alertas"`

---

## Milestone M11 — Checklist final de rastreabilidade

### Task 19: Checklist final contra o design da Fase 4

**Files:**
- Modify: `docs/plans/2026-12-30-fase4-notificacoes-design.md` (seção final, só anexar)

**Step 1-4: N/A** (checklist documental, não há código a testar).

**Step 3: Write minimal implementation**
Anexar ao final do design uma seção curta confirmando, item a item, que cada ponto das seções "1. Visão geral e arquitetura", "2. Modelo de dados", "3. Fluxo de disparo e job de retry" e "4. API e UI" do design tem uma Task correspondente nesta implementação (Tasks 1-18 acima), que a Premissa sobre não precisar de role Postgres nova (diferente das Fases 2/3) está documentada e justificada, e que nenhum item do "YAGNI — fora de escopo" (seção 5 do design) foi implementado.

**Step 5: Commit**
`git commit -m "docs: checklist de rastreabilidade fase 4 notificacoes de alertas"`

---

## Depois do plano: workflow de git (mesmo padrão das Fases 2/3)

Branch protection ativa em `main` (5 checks obrigatórios: `lint`, `test`, `isolation`, `dependency-scan`, `secret-scan`):

1. Branch própria para este plano (ex. `docs/fase4-notificacoes-plano`), commit deste arquivo, push, abrir PR, aguardar CI verde, squash merge.
2. Só depois disso, rodar `/turbocharge:build` a partir de `main` atualizada, numa branch própria para a implementação (ex. `feat/fase4-notificacoes`), com um PR por fase (ou por Milestone, se preferir granularidade menor) seguindo o mesmo processo de CI verde + squash merge antes de prosseguir para a próxima.
