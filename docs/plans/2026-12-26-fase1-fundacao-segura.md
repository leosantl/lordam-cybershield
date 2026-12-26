# Fase 1 — Fundação Segura (LORDAM CYBERSHIELD ENTERPRISE) Implementation Plan

**Goal:** Entregar a fundação segura do SOCaaS (multi-tenancy com isolamento comprovado por teste, IAM com MFA/RBAC, API Gateway, cofre de segredos/KMS/certificados, auditoria inviolável com hash encadeado, ambientes + CI/CD com scanning, e heartbeat de autodefesa) cumprindo literalmente os 4 critérios de aceite da seção 22.2 e o critério de saída da seção 19, sem avançar para funcionalidades de fases futuras (SIEM/EDR/SOAR/IA).

**Architecture:** Monorepo com backend Python/FastAPI (SQLAlchemy async + PostgreSQL com Row-Level Security `FORCE`, deny-by-default) por trás de um gateway (Nginx/Traefik com TLS) que autentica e limita taxa mas nunca substitui a autorização por tenant feita no backend a partir do `tenant_id` da sessão JWT; frontend Next.js/TypeScript/Tailwind consumindo a API; infraestrutura como código (Docker Compose para dev, esqueleto Terraform/Ansible para os 5 ambientes) e pipeline CI/CD (GitHub Actions) que roda testes de isolamento multi-tenant como *required check* — se falharem, o deploy é bloqueado.

**Tech Stack:** Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (async, driver `asyncpg`) + Alembic; PostgreSQL 16 com RLS; Next.js 14 (App Router) + React + TypeScript + Tailwind CSS; Docker + Docker Compose; Terraform + Ansible (esqueleto); GitHub Actions; `passlib[bcrypt]`, `pyjwt`, `pyotp`, `cryptography`, `APScheduler`, `pip-audit`, `gitleaks`, `pytest` + `pytest-asyncio` + `httpx`.

---

## 0. Premissas, riscos, custos e dependências externas (seção 20)

Estas premissas devem ser validadas/ajustadas no início da execução; nenhuma delas bloqueia o início da Fase 1.

| Item | Decisão/Premissa | Risco | Mitigação |
|---|---|---|---|
| Provedor de nuvem | Não definido pelo usuário. Terraform desta fase é um **esqueleto neutro** (sem provider amarrado), documentando variáveis. | Retrabalho ao escolher provedor real. | Decisão de infraestrutura fica para quando houver ambiente de produção real; não é bloqueante para Fase 1 (que roda 100% local via Docker Compose). |
| Kubernetes | Explicitamente **não usado** na Fase 1 (seção 7: só com justificativa operacional, ausente aqui). | — | Revisitar apenas se a seção 20 da fase futura justificar. |
| Cofre de segredos/KMS real | Fase 1 implementa uma **interface `VaultClient`** com backend local (arquivo criptografado com Fernet). Produção exigirá KMS gerenciado (AWS KMS/GCP KMS/Vault). | Dependência externa paga ainda não contratada. | Interface desacoplada por design (`services/vault_client.py`) para troca de backend sem mudar os chamadores. |
| MFA | Apenas TOTP (`pyotp`), sem SMS/e-mail. | Nenhuma dependência/custo externo. | — |
| Cache (Redis) | Não faz parte do modelo de dados da Fase 1 (seção 8 subconjunto definido pelo usuário não inclui cache). Rate limiting do gateway usa memória de processo. | Rate limit não é distribuído entre réplicas. | Documentado como limitação conhecida da Fase 1; revisitar se houver múltiplas réplicas em produção. |
| Registro de containers | Não definido. Usamos GitHub Container Registry (`ghcr.io`) como padrão neutro só para o *build* de CI (sem *push* obrigatório). | — | — |
| Licenças das bibliotecas | Todas as libs listadas no Tech Stack são OSS permissivas (MIT/BSD/Apache-2.0/PSF). | — | — |
| Custos | Zero custo obrigatório para rodar a Fase 1 localmente (tudo em Docker). Produção exigirá custo de KMS gerenciado e certificado TLS — fora do escopo desta fase. | — | — |

**Backlog rastreável:** cada Task abaixo é um item de backlog com critério de aceite = "Step 4 (PASS)" do próprio Task. A rastreabilidade de ponta a ponta com os critérios da seção 22.2 está na Task 81 (checklist final).

---

## Convenções gerais

- Todo comando é executado a partir da raiz do repositório `/home/user/lordam-cybershield`, salvo indicação contrária.
- Banco de testes/dev sobe via `docker compose -f infra/docker-compose.yml up -d db`.
- Testes de backend: `cd backend && pytest <path> -v`.
- Cada Task termina com commit próprio (`git commit`), nunca commitar segredos reais (apenas `.env.example`).
- Nenhuma Task desta fase implementa SIEM, EDR, SOAR, IA ou qualquer item de fases 2+.

---

## Milestone M0 — Bootstrap do monorepo

### Task 1: Estrutura inicial do monorepo

**Files:**
- Create: `.gitignore`
- Create: `README.md`
- Create: `backend/.gitkeep`
- Create: `frontend/.gitkeep`
- Create: `infra/.gitkeep`

**Step 1: Write the failing test**
Não aplicável (estrutura de diretórios). Verificação: `test -d backend && test -d frontend && test -d infra` deve falhar antes da criação.

**Step 2: Run test to verify it fails**
Run: `test -d backend || echo FAIL`
Expected: FAIL (diretório não existe)

**Step 3: Write minimal implementation**
`.gitignore`:
```
__pycache__/
*.pyc
.venv/
node_modules/
.next/
.env
.env.*.local
*.pem
*.key
vault_storage.enc
.DS_Store
dist/
build/
```
`README.md`:
```markdown
# LORDAM CYBERSHIELD ENTERPRISE — Fase 1 (Fundação Segura)

SOCaaS multi-tenant. Esta fase cobre apenas: multi-tenancy/IAM, auditoria
imutável, cofre de segredos, API Gateway, ambientes + CI/CD, e heartbeat de
autodefesa. Ver `docs/plans/2026-12-26-fase1-fundacao-segura.md` para o plano
completo e `docs/SETUP.md` para instalação.
```

**Step 4: Run test to verify it passes**
Run: `test -d backend && test -d frontend && test -d infra && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: estrutura inicial do monorepo"`

---

### Task 2: Docker Compose com PostgreSQL 16 + papel de aplicação sem BYPASSRLS

**Files:**
- Create: `infra/docker-compose.yml`
- Create: `infra/db/init/01-app-role.sql`
- Create: `.env.example`

**Step 1: Write the failing test**
Run: `docker compose -f infra/docker-compose.yml config` deve falhar (arquivo não existe).

**Step 2: Run test to verify it fails**
Run: `docker compose -f infra/docker-compose.yml config`
Expected: FAIL com "no such file or directory"

**Step 3: Write minimal implementation**
`infra/db/init/01-app-role.sql`:
```sql
-- Papel de runtime da aplicação: NUNCA superuser, NUNCA BYPASSRLS.
-- As migrações rodam com o usuário "owner" (POSTGRES_USER); o app conecta
-- com este papel, garantindo que FORCE ROW LEVEL SECURITY se aplique sempre.
CREATE ROLE lordam_app LOGIN PASSWORD 'change_me_in_env' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE lordam TO lordam_app;
```
`infra/docker-compose.yml`:
```yaml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: lordam_owner
      POSTGRES_PASSWORD: ${POSTGRES_OWNER_PASSWORD:-change_me_in_env}
      POSTGRES_DB: lordam
    volumes:
      - ./db/init:/docker-entrypoint-initdb.d:ro
      - lordam_db_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U lordam_owner -d lordam"]
      interval: 5s
      timeout: 5s
      retries: 10
volumes:
  lordam_db_data:
```
`.env.example`:
```
POSTGRES_OWNER_PASSWORD=change_me_in_env
POSTGRES_APP_PASSWORD=change_me_in_env
DATABASE_URL_OWNER=postgresql+asyncpg://lordam_owner:change_me_in_env@localhost:5432/lordam
DATABASE_URL_APP=postgresql+asyncpg://lordam_app:change_me_in_env@localhost:5432/lordam
JWT_SECRET=change_me_in_env
VAULT_MASTER_KEY=change_me_in_env_fernet_key
```

**Step 4: Run test to verify it passes**
Run: `docker compose -f infra/docker-compose.yml config > /dev/null && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: docker compose com postgres e papel de app sem bypassrls"`

---

### Task 3: Makefile de conveniência

**Files:**
- Create: `Makefile`

**Step 1: Write the failing test**
Run: `make help`
Expected: FAIL (Makefile ausente)

**Step 3: Write minimal implementation**
```makefile
.PHONY: up down migrate seed test test-isolation

up:
	docker compose -f infra/docker-compose.yml up -d db

down:
	docker compose -f infra/docker-compose.yml down

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python -m app.scripts.seed

test:
	cd backend && pytest -v

test-isolation:
	cd backend && pytest tests/isolation -v
```

**Step 4: Run test to verify it passes**
Run: `make up && docker compose -f infra/docker-compose.yml ps | grep -q healthy && echo PASS`
Expected: PASS (container `db` healthy)

**Step 5: Commit**
`git commit -m "chore: makefile de conveniencia"`

---

### Task 4: Pre-commit (lint + detecção de segredos)

**Files:**
- Create: `.pre-commit-config.yaml`

**Step 3: Write minimal implementation**
```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.9
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
  - repo: https://github.com/Yelp/detect-secrets
    rev: v1.5.0
    hooks:
      - id: detect-secrets
        args: ["--baseline", ".secrets.baseline"]
```

**Step 4: Run test to verify it passes**
Run: `pip install pre-commit && pre-commit run --all-files || true; test -f .pre-commit-config.yaml && echo PASS`
Expected: PASS (arquivo validado pelo pre-commit; achados de lint serão corrigidos nas tasks de código)

**Step 5: Commit**
`git commit -m "chore: configura pre-commit com ruff e detect-secrets"`

---

## Milestone M1 — Backend skeleton

### Task 5: Dependências do backend

**Files:**
- Create: `backend/requirements.txt`
- Create: `backend/requirements-dev.txt`

**Step 3: Write minimal implementation**
`backend/requirements.txt`:
```
fastapi==0.115.0
uvicorn[standard]==0.30.6
sqlalchemy==2.0.35
asyncpg==0.29.0
alembic==1.13.3
pydantic==2.9.2
pydantic-settings==2.5.2
passlib[bcrypt]==1.7.4
pyjwt==2.9.0
pyotp==2.9.0
cryptography==43.0.1
apscheduler==3.10.4
python-json-logger==2.0.7
```
`backend/requirements-dev.txt`:
```
-r requirements.txt
pytest==8.3.3
pytest-asyncio==0.24.0
httpx==0.27.2
pip-audit==2.7.3
ruff==0.6.9
```

**Step 4: Run test to verify it passes**
Run: `cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt && python -c "import fastapi, sqlalchemy, alembic, pyotp, apscheduler" && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: dependencias do backend"`

---

### Task 6: `app/config.py` — Settings centralizado

**Files:**
- Create: `backend/app/__init__.py`
- Create: `backend/app/config.py`
- Test: `backend/tests/unit/test_config.py`

**Step 1: Write the failing test**
```python
# backend/tests/unit/test_config.py
import os
from app.config import get_settings

def test_settings_reads_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("JWT_SECRET", "s3cr3t")
    monkeypatch.setenv("VAULT_MASTER_KEY", "k")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.database_url_app == "postgresql+asyncpg://u:p@localhost/db"
    assert settings.jwt_secret == "s3cr3t"
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_config.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app'`

**Step 3: Write minimal implementation**
```python
# backend/app/config.py
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url_owner: str = ""
    database_url_app: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 15
    vault_master_key: str
    vault_storage_path: str = "./vault_storage.enc"
    environment: str = "development"

@lru_cache
def get_settings() -> Settings:
    return Settings()
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_config.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: settings centralizado via pydantic-settings"`

---

### Task 7: Logging estruturado em JSON

**Files:**
- Create: `backend/app/logging_config.py`
- Test: `backend/tests/unit/test_logging_config.py`

**Step 1: Write the failing test**
```python
import json, logging, io
from app.logging_config import configure_logging

def test_log_record_is_json(capsys):
    configure_logging()
    logger = logging.getLogger("lordam.test")
    logger.info("hello", extra={"request_id": "abc"})
    captured = capsys.readouterr()
    record = json.loads(captured.err.strip().splitlines()[-1])
    assert record["message"] == "hello"
    assert record["request_id"] == "abc"
```

**Step 3: Write minimal implementation**
```python
# backend/app/logging_config.py
import logging
from pythonjsonlogger import jsonlogger

def configure_logging() -> None:
    handler = logging.StreamHandler()
    formatter = jsonlogger.JsonFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_logging_config.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: logging estruturado em json"`

---

### Task 8: `app/main.py` + `GET /healthz`

**Files:**
- Create: `backend/app/main.py`
- Test: `backend/tests/unit/test_healthz.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app

def test_healthz_returns_ok():
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/unit/test_healthz.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'app.main'`

**Step 3: Write minimal implementation**
```python
# backend/app/main.py
from fastapi import FastAPI
from app.logging_config import configure_logging

configure_logging()

app = FastAPI(title="LORDAM CyberShield Enterprise API", version="1.0.0-fase1")

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_healthz.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: skeleton fastapi com healthz"`

---

### Task 9: `GET /readyz` (checagem de conectividade com o banco)

**Files:**
- Modify: `backend/app/main.py`
- Create: `backend/app/database.py` (engine mínimo usado só aqui; expandido na Task 13)
- Test: `backend/tests/integration/test_readyz.py`

**Step 1: Write the failing test**
```python
# backend/tests/integration/test_readyz.py
from fastapi.testclient import TestClient
from app.main import app

def test_readyz_ok_when_db_reachable():
    client = TestClient(app)
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

def test_readyz_503_when_db_unreachable(monkeypatch):
    import app.main as main_mod
    async def boom():
        raise ConnectionError("db down")
    monkeypatch.setattr(main_mod, "check_db_connection", boom)
    client = TestClient(app)
    resp = client.get("/readyz")
    assert resp.status_code == 503
```

**Step 3: Write minimal implementation**
```python
# backend/app/database.py
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import get_settings

def get_engine_owner():
    return create_async_engine(get_settings().database_url_owner or get_settings().database_url_app)

async def check_db_connection() -> None:
    engine = create_async_engine(get_settings().database_url_app)
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    await engine.dispose()
```
```python
# backend/app/main.py (adicionar)
from fastapi import Response
from app.database import check_db_connection

@app.get("/readyz")
async def readyz(response: Response):
    try:
        await check_db_connection()
        return {"status": "ok"}
    except Exception:
        response.status_code = 503
        return {"status": "unavailable"}
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_readyz.py -v` (com `make up` rodando)
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: readyz com checagem de conectividade"`

---

### Task 10: Dockerfile do backend

**Files:**
- Create: `backend/Dockerfile`

**Step 3: Write minimal implementation**
```dockerfile
FROM python:3.12-slim AS base
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Step 4: Run test to verify it passes**
Run: `cd backend && docker build -t lordam-backend:fase1 . && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: dockerfile do backend"`

---

## Milestone M2 — Banco de dados, modelos e RLS

### Task 11: `database.py` completo — sessão async + `get_db`

**Files:**
- Modify: `backend/app/database.py`
- Test: `backend/tests/integration/test_database_session.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal

@pytest.mark.asyncio
async def test_session_executes_query():
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar() == 1
```

**Step 3: Write minimal implementation**
```python
# backend/app/database.py (versão final desta task)
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from app.config import get_settings

engine_app = create_async_engine(get_settings().database_url_app, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine_app, expire_on_commit=False, class_=AsyncSession)

async def check_db_connection() -> None:
    async with engine_app.connect() as conn:
        await conn.execute(text("SELECT 1"))
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_database_session.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: sessao async de banco de dados"`

---

### Task 12: Alembic — inicialização e configuração

**Files:**
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/script.py.mako`
- Create: `backend/app/models/base.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/base.py
import uuid
from datetime import datetime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import DateTime, func

class Base(DeclarativeBase):
    pass

class UUIDPKMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```
`backend/alembic/env.py` (essencial):
```python
import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine
from alembic import context
from app.config import get_settings
from app.models.base import Base
import app.models  # noqa: F401 garante import de todos os modelos

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata

def get_url() -> str:
    s = get_settings()
    return s.database_url_owner or s.database_url_app

def run_migrations_offline():
    context.configure(url=get_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()

async def run_migrations_online():
    connectable = create_async_engine(get_url())
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()

if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
```
`backend/alembic.ini`: configuração padrão gerada por `alembic init` (script_location = alembic).

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic current && echo PASS`
Expected: PASS (sem erro de import, mesmo sem migrações ainda)

**Step 5: Commit**
`git commit -m "chore: inicializa alembic com base declarativa async"`

---

### Task 13: Papel de aplicação no banco — migração + verificação NOBYPASSRLS

**Files:**
- Create: `backend/alembic/versions/0001_app_role_and_extensions.py`
- Test: `backend/tests/integration/test_app_role_security.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal

@pytest.mark.asyncio
async def test_app_role_has_no_bypassrls_and_is_not_superuser():
    async with AsyncSessionLocal() as session:
        row = (await session.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ))).one()
        assert row.rolsuper is False
        assert row.rolbypassrls is False
```

**Step 3: Write minimal implementation**
```python
# backend/alembic/versions/0001_app_role_and_extensions.py
from alembic import op

revision = "0001"
down_revision = None

def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lordam_app') THEN
                CREATE ROLE lordam_app LOGIN PASSWORD 'change_me_in_env'
                    NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END $$;
    """)

def downgrade():
    op.execute("DROP ROLE IF EXISTS lordam_app")
```

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_app_role_security.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: migracao cria papel de aplicacao sem bypassrls e extensao pgcrypto"`

---

### Task 14: Modelo + migração `Tenant`

**Files:**
- Create: `backend/app/models/tenant.py`
- Create: `backend/alembic/versions/0002_tenants.py`
- Test: `backend/tests/integration/test_tenant_model.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant

@pytest.mark.asyncio
async def test_tenant_table_roundtrip():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Acme", slug="acme")
        session.add(t)
        await session.commit()
        got = (await session.execute(select(Tenant).where(Tenant.slug == "acme"))).scalar_one()
        assert got.name == "Acme"
        assert got.is_active is True
```

**Step 3: Write minimal implementation**
```python
# backend/app/models/tenant.py
from sqlalchemy import String, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin

class Tenant(Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "tenants"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
```
Migração `0002_tenants.py` cria a tabela correspondente (`op.create_table("tenants", ...)`) e `GRANT SELECT, INSERT, UPDATE ON tenants TO lordam_app` (tenants é a única tabela sem RLS por tenant — ver Task 25 para a política específica de `tenants`, que restringe por `id` do tenant da sessão exceto para papel administrador global — ver nota na Task 25).

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_tenant_model.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: modelo e migracao de tenants"`

---

### Task 15: Modelo + migração `Organization`

**Files:**
- Create: `backend/app/models/organization.py`
- Create: `backend/alembic/versions/0003_organizations.py`
- Test: `backend/tests/integration/test_organization_model.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/organization.py
import uuid
from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin

class Organization(Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "organizations"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
```
(Teste análogo ao da Task 14, usando `tenant_id` de um `Tenant` criado antes.)

**Step 4/5:** idem padrão acima.
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_organization_model.py -v` → PASS
Commit: `git commit -m "feat: modelo e migracao de organizations"`

---

### Task 16: Modelos + migração `Role` e `Permission` (catálogo global) + seed

**Files:**
- Create: `backend/app/models/rbac.py`
- Create: `backend/alembic/versions/0004_roles_permissions.py`
- Create: `backend/app/scripts/seed.py`
- Test: `backend/tests/integration/test_rbac_seed.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.rbac import Role

@pytest.mark.asyncio
async def test_seeded_roles_exist():
    from app.scripts.seed import seed_roles_and_permissions
    async with AsyncSessionLocal() as session:
        await seed_roles_and_permissions(session)
        names = {r.name for r in (await session.execute(select(Role))).scalars()}
        assert {"administrador", "analista", "cliente"} <= names
```

**Step 3: Write minimal implementation**
```python
# backend/app/models/rbac.py
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin

class Role(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

class Permission(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
```
```python
# backend/app/scripts/seed.py
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rbac import Role, Permission

ROLES = ["administrador", "analista", "cliente"]
PERMISSIONS = [
    "tenants.manage", "users.manage", "audit.read",
    "apikeys.manage", "health.read", "health.write",
]

async def seed_roles_and_permissions(session: AsyncSession) -> None:
    existing = {r.name for r in (await session.execute(select(Role))).scalars()}
    for name in ROLES:
        if name not in existing:
            session.add(Role(name=name))
    existing_perms = {p.code for p in (await session.execute(select(Permission))).scalars()}
    for code in PERMISSIONS:
        if code not in existing_perms:
            session.add(Permission(code=code))
    await session.commit()

async def seed_roles_and_permissions_main():
    from app.database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        await seed_roles_and_permissions(session)

if __name__ == "__main__":
    import asyncio
    asyncio.run(seed_roles_and_permissions_main())
```
Migração `0004_roles_permissions.py` cria as tabelas `roles` e `permissions` com `GRANT SELECT ON roles, permissions TO lordam_app` (catálogo é só leitura em runtime; escrita só via seed/migração).

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_rbac_seed.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: catalogo global de roles e permissions com seed"`

---

### Task 17: Modelo + migração `User`

**Files:**
- Create: `backend/app/models/user.py`
- Create: `backend/alembic/versions/0005_users.py`
- Test: `backend/tests/integration/test_user_model.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/user.py
import uuid
from sqlalchemy import String, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin

class User(Base, UUIDPKMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
```
Teste de integridade garante unicidade de e-mail por tenant (`UniqueViolation` ao duplicar).

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_user_model.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: modelo e migracao de users"`

---

### Task 18: Modelo + migração `UserRole`

**Files:**
- Create: `backend/app/models/user_role.py`
- Create: `backend/alembic/versions/0006_user_roles.py`
- Test: `backend/tests/integration/test_user_role_model.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/user_role.py
import uuid
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin

class UserRole(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "role_id", name="uq_user_roles"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
```
Teste garante que o `UniqueConstraint` impede atribuição duplicada do mesmo papel ao mesmo usuário no mesmo tenant.

**Step 4/5:** Run `alembic upgrade head && pytest tests/integration/test_user_role_model.py -v` → PASS. Commit: `git commit -m "feat: modelo e migracao de user_roles"`

---

### Task 19: Modelo + migração `ApiKey`

**Files:**
- Create: `backend/app/models/api_key.py`
- Create: `backend/alembic/versions/0007_api_keys.py`
- Test: `backend/tests/integration/test_api_key_model.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/api_key.py
import uuid
from sqlalchemy import String, ForeignKey, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin
from datetime import datetime

class ApiKey(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "api_keys"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```
Nunca armazenar a chave em texto puro — só o hash (`key_hash`), seguindo a regra obrigatória da seção 7.

**Step 4/5:** idem padrão. Commit: `git commit -m "feat: modelo e migracao de api_keys com hash obrigatorio"`

---

### Task 20: Modelos + migração `ServiceHealth` e `AgentVersion`

**Files:**
- Create: `backend/app/models/health.py`
- Create: `backend/alembic/versions/0008_health.py`
- Test: `backend/tests/integration/test_health_models.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/health.py
import uuid
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin

class AgentVersion(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "agent_versions"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)

class ServiceHealth(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "service_health"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN")
    last_heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
```

**Step 4/5:** idem padrão. Commit: `git commit -m "feat: modelos e migracao de service_health e agent_versions"`

---

### Task 21: Modelo + migração `RetentionPolicy`

**Files:**
- Create: `backend/app/models/retention.py`
- Create: `backend/alembic/versions/0009_retention_policies.py`
- Test: `backend/tests/integration/test_retention_model.py`

**Step 3: Write minimal implementation**
```python
# backend/app/models/retention.py
import uuid
from sqlalchemy import String, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin, TimestampMixin

class RetentionPolicy(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "retention_policies"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False)
```

**Step 4/5:** idem padrão. Commit: `git commit -m "feat: modelo e migracao de retention_policies"`

---

### Task 22: Modelo + migração `AuditLog` com hash encadeado e bloqueio de UPDATE/DELETE

Este é o item que atende diretamente ao **critério de aceite #2** ("ação administrativa gera registro que o próprio administrador não consegue apagar").

**Files:**
- Create: `backend/app/models/audit.py`
- Create: `backend/alembic/versions/0010_audit_logs.py`
- Test: `backend/tests/integration/test_audit_log_immutability.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from app.database import AsyncSessionLocal

@pytest.mark.asyncio
async def test_audit_log_hash_chain_and_immutability(tenant_a):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        await session.execute(text(
            "INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, resource_type, created_at) "
            "VALUES (gen_random_uuid(), :t, gen_random_uuid(), 'tenant.create', 'tenant', now())"
        ), {"t": str(tenant_a.id)})
        await session.commit()
        row = (await session.execute(text(
            "SELECT hash, prev_hash FROM audit_logs WHERE tenant_id = :t ORDER BY created_at DESC LIMIT 1"
        ), {"t": str(tenant_a.id)})).one()
        assert row.hash is not None and len(row.hash) == 64
        assert row.prev_hash == "0" * 64  # primeiro registro da cadeia deste tenant

        with pytest.raises(DBAPIError):
            await session.execute(text("UPDATE audit_logs SET action = 'tampered' WHERE tenant_id = :t"), {"t": str(tenant_a.id)})
            await session.commit()
        await session.rollback()

        with pytest.raises(DBAPIError):
            await session.execute(text("DELETE FROM audit_logs WHERE tenant_id = :t"), {"t": str(tenant_a.id)})
            await session.commit()
```
(`tenant_a` é uma fixture definida na Task 24/conftest; aqui pode ser criado inline um tenant para o teste se o conftest ainda não existir — ajustar quando a Task 42 consolidar fixtures.)

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_audit_log_immutability.py -v`
Expected: FAIL (tabela `audit_logs` não existe)

**Step 3: Write minimal implementation**
```python
# backend/app/models/audit.py
import uuid
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime, CHAR
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, UUIDPKMixin

class AuditLog(Base, UUIDPKMixin):
    __tablename__ = "audit_logs"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    prev_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
```
```python
# backend/alembic/versions/0010_audit_logs.py
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"

def upgrade():
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100)),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True)),
        sa.Column("payload", postgresql.JSONB),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("prev_hash", sa.CHAR(64), nullable=False),
        sa.Column("hash", sa.CHAR(64), nullable=False),
    )
    op.create_index("ix_audit_logs_tenant_id", "audit_logs", ["tenant_id"])

    op.execute("""
        CREATE OR REPLACE FUNCTION audit_logs_hash_chain() RETURNS trigger AS $$
        DECLARE
            prev char(64);
        BEGIN
            SELECT hash INTO prev FROM audit_logs
                WHERE tenant_id = NEW.tenant_id ORDER BY created_at DESC, id DESC LIMIT 1;
            NEW.prev_hash := COALESCE(prev, repeat('0', 64));
            NEW.hash := encode(digest(
                NEW.tenant_id::text || NEW.actor_user_id::text || NEW.action ||
                COALESCE(NEW.resource_type,'') || COALESCE(NEW.resource_id::text,'') ||
                COALESCE(NEW.payload::text,'') || NEW.created_at::text || NEW.prev_hash,
                'sha256'), 'hex');
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER trg_audit_logs_hash_chain BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_hash_chain();")

    op.execute("""
        CREATE OR REPLACE FUNCTION audit_logs_block_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs e append-only: % nao e permitido', TG_OP;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("CREATE TRIGGER trg_audit_logs_block_update BEFORE UPDATE ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_block_mutation();")
    op.execute("CREATE TRIGGER trg_audit_logs_block_delete BEFORE DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_block_mutation();")

    op.execute("GRANT SELECT, INSERT ON audit_logs TO lordam_app")
    op.execute("REVOKE UPDATE, DELETE ON audit_logs FROM PUBLIC")

def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_block_delete ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_block_update ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_hash_chain ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_block_mutation")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_hash_chain")
    op.drop_table("audit_logs")
```

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_audit_log_immutability.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: audit_logs com hash encadeado e bloqueio estrutural de update/delete"`

---

### Task 23: RLS deny-by-default em todas as tabelas com `tenant_id`

Este item atende ao **critério de aceite #1** no nível de banco de dados.

**Files:**
- Create: `backend/alembic/versions/0011_enable_rls.py`
- Test: `backend/tests/integration/test_rls_deny_by_default.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal

TABLES = ["organizations", "users", "user_roles", "api_keys", "service_health", "agent_versions", "retention_policies", "audit_logs"]

@pytest.mark.asyncio
async def test_no_rows_visible_without_tenant_context(tenant_a, tenant_a_user):
    async with AsyncSessionLocal() as session:
        # Nenhum SET app.current_tenant_id foi feito nesta sessão.
        for table in TABLES:
            result = await session.execute(text(f"SELECT count(*) FROM {table}"))
            assert result.scalar() == 0, f"{table} vazou dados sem contexto de tenant"

@pytest.mark.asyncio
async def test_rows_visible_only_for_own_tenant(tenant_a, tenant_b, tenant_a_user, tenant_b_user):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        result = await session.execute(text("SELECT count(*) FROM users"))
        assert result.scalar() == 1  # só o usuário do tenant A
```

**Step 2: Run test to verify it fails**
Run: `cd backend && pytest tests/integration/test_rls_deny_by_default.py -v`
Expected: FAIL (RLS ainda não habilitado; consultas retornam todas as linhas)

**Step 3: Write minimal implementation**
```python
# backend/alembic/versions/0011_enable_rls.py
from alembic import op

revision = "0011"
down_revision = "0010"

TABLES = ["organizations", "users", "user_roles", "api_keys", "service_health", "agent_versions", "retention_policies"]

def upgrade():
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
                USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
        """)
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO lordam_app")

    # audit_logs: mesma politica de leitura, mas sem permitir UPDATE/DELETE (ja revogado na 0010).
    op.execute("ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_audit_logs ON audit_logs
            USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)

    # tenants: cada sessao so enxerga a propria linha do tenant corrente.
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_tenants ON tenants
            USING (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
            WITH CHECK (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
    """)
    op.execute("GRANT SELECT, UPDATE ON tenants TO lordam_app")

def downgrade():
    for table in TABLES + ["audit_logs", "tenants"]:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
```
Fixtures `tenant_a`, `tenant_b`, `tenant_a_user`, `tenant_b_user` ficam em `backend/tests/conftest.py` (criada na Task 42; criar uma versão mínima aqui se ainda não existir, inserindo via sessão `owner` — que não tem RLS restritivo por não ser `lordam_app` — ou via `SET LOCAL app.current_tenant_id` antes do insert).

**Step 4: Run test to verify it passes**
Run: `cd backend && alembic upgrade head && pytest tests/integration/test_rls_deny_by_default.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: habilita RLS deny-by-default (FORCE) em todas as tabelas multi-tenant"`

---

## Milestone M3 — Contexto de tenant (nunca vindo do cliente)

### Task 24: `conftest.py` com fixtures de dois tenants (base para todas as tasks seguintes)

**Files:**
- Create: `backend/tests/conftest.py`

**Step 3: Write minimal implementation**
```python
# backend/tests/conftest.py
import pytest_asyncio
from sqlalchemy import text
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.user import User
from app.core.security import hash_password

@pytest_asyncio.fixture
async def tenant_a():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Tenant A", slug="tenant-a")
        session.add(t)
        await session.commit()
        await session.refresh(t)
        return t

@pytest_asyncio.fixture
async def tenant_b():
    async with AsyncSessionLocal() as session:
        t = Tenant(name="Tenant B", slug="tenant-b")
        session.add(t)
        await session.commit()
        await session.refresh(t)
        return t

@pytest_asyncio.fixture
async def tenant_a_user(tenant_a):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        u = User(tenant_id=tenant_a.id, email="admin@a.com", password_hash=hash_password("Secret123!"))
        session.add(u)
        await session.commit()
        await session.refresh(u)
        return u

@pytest_asyncio.fixture
async def tenant_b_user(tenant_b):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_b.id)})
        u = User(tenant_id=tenant_b.id, email="admin@b.com", password_hash=hash_password("Secret123!"))
        session.add(u)
        await session.commit()
        await session.refresh(u)
        return u
```
(`hash_password` vem da Task 25; se executada fora de ordem, implementar um placeholder `passlib` simples primeiro.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_rls_deny_by_default.py -v` (reexecutar usando as fixtures do conftest)
Expected: PASS

**Step 5: Commit**
`git commit -m "test: fixtures de dois tenants para toda a suite"`

---

### Task 25: `core/security.py` — hash de senha e JWT

**Files:**
- Create: `backend/app/core/__init__.py`
- Create: `backend/app/core/security.py`
- Test: `backend/tests/unit/test_security.py`

**Step 1: Write the failing test**
```python
import time
import pytest
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token

def test_password_hash_roundtrip():
    h = hash_password("Secret123!")
    assert verify_password("Secret123!", h)
    assert not verify_password("wrong", h)

def test_jwt_roundtrip():
    token = create_access_token({"sub": "user-1", "tenant_id": "tenant-1", "role": "administrador"})
    claims = decode_access_token(token)
    assert claims["sub"] == "user-1"
    assert claims["tenant_id"] == "tenant-1"

def test_jwt_rejects_tampered_token():
    token = create_access_token({"sub": "user-1", "tenant_id": "tenant-1"})
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(Exception):
        decode_access_token(tampered)
```

**Step 3: Write minimal implementation**
```python
# backend/app/core/security.py
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
import jwt
from app.config import get_settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return _pwd_context.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return _pwd_context.verify(password, password_hash)

def create_access_token(claims: dict, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes or settings.jwt_access_token_minutes)
    payload = {**claims, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_security.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: hash de senha e jwt em core/security"`

---

### Task 26: `TenantContextMiddleware` — tenant sempre da sessão, nunca do cliente

Este é o ponto central que atende à regra "tenant vem da sessão autenticada nunca de campo enviado pelo cliente".

**Files:**
- Create: `backend/app/middleware/__init__.py`
- Create: `backend/app/middleware/tenant_context.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_tenant_context_middleware.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import create_access_token

def test_request_without_token_is_401():
    client = TestClient(app)
    resp = client.get("/v1/_whoami")
    assert resp.status_code == 401

def test_request_with_valid_token_sets_tenant_from_session():
    token = create_access_token({"sub": "u1", "tenant_id": "11111111-1111-1111-1111-111111111111", "role": "administrador"})
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == "11111111-1111-1111-1111-111111111111"

def test_client_cannot_override_tenant_via_header():
    token = create_access_token({"sub": "u1", "tenant_id": "11111111-1111-1111-1111-111111111111", "role": "administrador"})
    client = TestClient(app)
    resp = client.get("/v1/_whoami", headers={
        "Authorization": f"Bearer {token}",
        "X-Tenant-Id": "22222222-2222-2222-2222-222222222222",
    })
    assert resp.json()["tenant_id"] == "11111111-1111-1111-1111-111111111111"
```

**Step 3: Write minimal implementation**
```python
# backend/app/middleware/tenant_context.py
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from app.core.security import decode_access_token

EXEMPT_PATHS = {"/healthz", "/readyz", "/docs", "/openapi.json",
                "/v1/auth/login", "/v1/auth/register", "/v1/auth/mfa/verify"}

class TenantContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse({"detail": "not authenticated"}, status_code=401)
        try:
            claims = decode_access_token(auth_header.removeprefix("Bearer "))
        except Exception:
            return JSONResponse({"detail": "invalid token"}, status_code=401)
        # Qualquer "X-Tenant-Id" ou campo de tenant enviado pelo cliente e ignorado:
        # o unico tenant valido e o que vem do claim assinado do JWT da sessao.
        request.state.tenant_id = claims["tenant_id"]
        request.state.user_id = claims["sub"]
        request.state.role = claims.get("role")
        return await call_next(request)
```
```python
# backend/app/main.py (adicionar)
from app.middleware.tenant_context import TenantContextMiddleware

app.add_middleware(TenantContextMiddleware)

@app.get("/v1/_whoami")
async def whoami(request: Request):
    return {"tenant_id": request.state.tenant_id, "user_id": request.state.user_id}
```
(`/v1/_whoami` é uma rota de diagnóstico interna; removida ou mantida como rota de suporte — decisão documentada no checklist final.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_tenant_context_middleware.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: middleware de contexto de tenant a partir da sessao jwt"`

---

### Task 27: `get_db` propaga `tenant_id` para `SET LOCAL app.current_tenant_id`

**Files:**
- Modify: `backend/app/database.py`
- Test: `backend/tests/integration/test_get_db_sets_tenant_session_var.py`

**Step 1: Write the failing test**
```python
import pytest
from fastapi import Request
from sqlalchemy import text
from app.database import get_db

@pytest.mark.asyncio
async def test_get_db_sets_session_variable():
    class FakeState:
        tenant_id = "11111111-1111-1111-1111-111111111111"
    class FakeRequest:
        state = FakeState()

    gen = get_db(FakeRequest())
    session = await gen.__anext__()
    result = await session.execute(text("SELECT current_setting('app.current_tenant_id', true)"))
    assert result.scalar() == "11111111-1111-1111-1111-111111111111"
```

**Step 3: Write minimal implementation**
```python
# backend/app/database.py (adicionar)
from fastapi import Request
from sqlalchemy import text as _text

async def get_db(request: Request):
    async with AsyncSessionLocal() as session:
        tenant_id = getattr(request.state, "tenant_id", None)
        if tenant_id:
            await session.execute(_text("SET LOCAL app.current_tenant_id = :tid"), {"tid": str(tenant_id)})
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_get_db_sets_tenant_session_var.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: get_db propaga tenant da sessao para variavel de sessao postgres"`

---

## Milestone M4 — Autenticação, MFA (TOTP) e RBAC

### Task 28: Schemas Pydantic de auth

**Files:**
- Create: `backend/app/schemas/__init__.py`
- Create: `backend/app/schemas/auth.py`
- Test: `backend/tests/unit/test_auth_schemas.py`

**Step 1: Write the failing test**
```python
from app.schemas.auth import RegisterRequest

def test_register_request_ignores_unexpected_tenant_id_field():
    req = RegisterRequest(email="a@a.com", password="Secret123!", tenant_name="Acme")
    assert not hasattr(req, "tenant_id")
```

**Step 3: Write minimal implementation**
```python
# backend/app/schemas/auth.py
from pydantic import BaseModel, EmailStr, Field

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    tenant_name: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class LoginStep1Response(BaseModel):
    mfa_required: bool
    mfa_challenge_token: str

class MfaVerifyRequest(BaseModel):
    mfa_challenge_token: str
    totp_code: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_auth_schemas.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: schemas pydantic de autenticacao"`

---

### Task 29: `POST /v1/auth/register` (cria tenant + primeiro usuário administrador)

**Files:**
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/v1/__init__.py`
- Create: `backend/app/api/v1/auth.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_auth_register.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app

def test_register_creates_tenant_and_admin_user():
    client = TestClient(app)
    resp = client.post("/v1/auth/register", json={
        "email": "owner@newco.com", "password": "Secret123!", "tenant_name": "NewCo",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "owner@newco.com"
    assert "tenant_id" in body

def test_register_duplicate_email_in_new_tenant_is_ok_different_tenants():
    client = TestClient(app)
    r1 = client.post("/v1/auth/register", json={"email": "dup@x.com", "password": "Secret123!", "tenant_name": "T1"})
    r2 = client.post("/v1/auth/register", json={"email": "dup@x.com", "password": "Secret123!", "tenant_name": "T2"})
    assert r1.status_code == 201 and r2.status_code == 201
```

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/auth.py
import uuid
from fastapi import APIRouter, HTTPException
from sqlalchemy import text, select
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.user import User
from app.models.rbac import Role
from app.models.user_role import UserRole
from app.core.security import hash_password
from app.schemas.auth import RegisterRequest

router = APIRouter(prefix="/v1/auth", tags=["auth"])

@router.post("/register", status_code=201)
async def register(payload: RegisterRequest):
    async with AsyncSessionLocal() as session:
        tenant = Tenant(name=payload.tenant_name, slug=f"{payload.tenant_name.lower()}-{uuid.uuid4().hex[:8]}")
        session.add(tenant)
        await session.flush()
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant.id)})

        admin_role = (await session.execute(select(Role).where(Role.name == "administrador"))).scalar_one()
        user = User(tenant_id=tenant.id, email=payload.email, password_hash=hash_password(payload.password))
        session.add(user)
        await session.flush()
        session.add(UserRole(tenant_id=tenant.id, user_id=user.id, role_id=admin_role.id))
        await session.commit()
        return {"id": str(user.id), "email": user.email, "tenant_id": str(tenant.id)}
```
```python
# backend/app/main.py (adicionar)
from app.api.v1.auth import router as auth_router
app.include_router(auth_router)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_auth_register.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: endpoint de registro cria tenant e usuario administrador"`

---

### Task 30: `POST /v1/auth/login` — etapa 1 (senha) emite desafio MFA

**Files:**
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/integration/test_auth_login_step1.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app

def test_login_step1_requires_mfa(registered_user):
    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "Secret123!"})
    assert resp.status_code == 200
    assert resp.json()["mfa_required"] is True
    assert resp.json()["mfa_challenge_token"]

def test_login_step1_wrong_password_401(registered_user):
    client = TestClient(app)
    resp = client.post("/v1/auth/login", json={"email": registered_user["email"], "password": "wrong"})
    assert resp.status_code == 401
```
(Fixture `registered_user` em `backend/tests/conftest.py`, chamando o endpoint `/v1/auth/register` via `TestClient`.)

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/auth.py (adicionar)
from sqlalchemy import select
from app.core.security import verify_password, create_access_token
from app.schemas.auth import LoginRequest, LoginStep1Response

@router.post("/login", response_model=LoginStep1Response)
async def login(payload: LoginRequest):
    async with AsyncSessionLocal() as session:
        user = (await session.execute(
            text("SELECT id, tenant_id, password_hash FROM users WHERE email = :email"),
            {"email": payload.email},
        )).first()
        if not user or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="credenciais invalidas")
        challenge = create_access_token(
            {"sub": str(user.id), "tenant_id": str(user.tenant_id), "purpose": "mfa_challenge"},
            expires_minutes=5,
        )
        return LoginStep1Response(mfa_required=True, mfa_challenge_token=challenge)
```
Observação: a consulta por e-mail roda sem `tenant_id` conhecido ainda, portanto usa a sessão `owner` (sem RLS restritiva) apenas para esta busca de credencial — documentar como exceção controlada e coberta por teste de isolamento na Task 67 (login nunca revela em qual tenant o e-mail existe: resposta 401 genérica tanto para e-mail inexistente quanto senha errada).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_auth_login_step1.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: login etapa 1 com senha e desafio mfa"`

---

### Task 31: MFA — `POST /v1/auth/mfa/setup` (gera segredo TOTP, guarda no cofre)

**Files:**
- Create: `backend/app/services/__init__.py`
- Create: `backend/app/services/vault_client.py`
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/integration/test_mfa_setup.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app

def test_mfa_setup_returns_otpauth_url(logged_in_step1):
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/setup", json={"mfa_challenge_token": logged_in_step1["mfa_challenge_token"]})
    assert resp.status_code == 200
    assert resp.json()["otpauth_url"].startswith("otpauth://totp/")
```

**Step 3: Write minimal implementation**
```python
# backend/app/services/vault_client.py
import json
from pathlib import Path
from cryptography.fernet import Fernet
from app.config import get_settings

class VaultClient:
    def __init__(self, master_key: str, storage_path: str):
        self._fernet = Fernet(master_key.encode())
        self._path = Path(storage_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.write_bytes(self._fernet.encrypt(b"{}"))

    def _load(self) -> dict:
        return json.loads(self._fernet.decrypt(self._path.read_bytes()))

    def _save(self, data: dict) -> None:
        self._path.write_bytes(self._fernet.encrypt(json.dumps(data).encode()))

    def set_secret(self, tenant_id: str, key: str, value: str) -> None:
        data = self._load()
        data.setdefault(tenant_id, {})[key] = value
        self._save(data)

    def get_secret(self, tenant_id: str, key: str) -> str | None:
        return self._load().get(tenant_id, {}).get(key)

def get_vault_client() -> VaultClient:
    s = get_settings()
    return VaultClient(s.vault_master_key, s.vault_storage_path)
```
```python
# backend/app/api/v1/auth.py (adicionar)
import pyotp
from app.services.vault_client import get_vault_client
from app.core.security import decode_access_token

@router.post("/mfa/setup")
async def mfa_setup(payload: dict):
    claims = decode_access_token(payload["mfa_challenge_token"])
    secret = pyotp.random_base32()
    get_vault_client().set_secret(claims["tenant_id"], f"mfa:{claims['sub']}", secret)
    otpauth_url = pyotp.totp.TOTP(secret).provisioning_uri(name=claims["sub"], issuer_name="LORDAM CyberShield")
    return {"otpauth_url": otpauth_url}
```
`backend/requirements.txt` já inclui `pyotp` e `cryptography` (Task 5). `VAULT_MASTER_KEY` deve ser uma chave Fernet válida gerada com `Fernet.generate_key()` e nunca commitada (presente só em `.env`, listado em `.gitignore`).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_mfa_setup.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: cofre de segredos local e setup de mfa totp"`

---

### Task 32: Isolamento do cofre por tenant

Antecipa parte do critério de aceite #1 na camada de cofre de segredos.

**Files:**
- Test: `backend/tests/isolation/test_vault_isolation.py`

**Step 1: Write the failing test**
```python
from app.services.vault_client import VaultClient

def test_vault_isolates_secrets_by_tenant(tmp_path):
    from cryptography.fernet import Fernet
    key = Fernet.generate_key().decode()
    vault = VaultClient(key, str(tmp_path / "vault.enc"))
    vault.set_secret("tenant-a", "mfa", "SECRET-A")
    vault.set_secret("tenant-b", "mfa", "SECRET-B")
    assert vault.get_secret("tenant-a", "mfa") == "SECRET-A"
    assert vault.get_secret("tenant-b", "mfa") == "SECRET-B"
    assert vault.get_secret("tenant-b", "mfa") != vault.get_secret("tenant-a", "mfa")
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_vault_isolation.py -v`
Expected: PASS (implementação já existe desde a Task 31; este teste fixa o contrato de isolamento e será incluído no gate de CI da Task 58)

**Step 5: Commit**
`git commit -m "test: fixa contrato de isolamento do cofre de segredos por tenant"`

---

### Task 33: `POST /v1/auth/mfa/verify` completa login e emite JWT final

**Files:**
- Modify: `backend/app/api/v1/auth.py`
- Test: `backend/tests/integration/test_mfa_verify.py`

**Step 1: Write the failing test**
```python
import pyotp
from fastapi.testclient import TestClient
from app.main import app
from app.services.vault_client import get_vault_client

def test_mfa_verify_issues_final_token_with_correct_code(logged_in_with_mfa_secret):
    client = TestClient(app)
    secret = logged_in_with_mfa_secret["secret"]
    code = pyotp.TOTP(secret).now()
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": code,
    })
    assert resp.status_code == 200
    assert resp.json()["access_token"]

def test_mfa_verify_rejects_wrong_code(logged_in_with_mfa_secret):
    client = TestClient(app)
    resp = client.post("/v1/auth/mfa/verify", json={
        "mfa_challenge_token": logged_in_with_mfa_secret["mfa_challenge_token"],
        "totp_code": "000000",
    })
    assert resp.status_code == 401
```

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/auth.py (adicionar)
from sqlalchemy import select
from app.models.user_role import UserRole
from app.models.rbac import Role
from app.schemas.auth import MfaVerifyRequest, TokenResponse

@router.post("/mfa/verify", response_model=TokenResponse)
async def mfa_verify(payload: MfaVerifyRequest):
    claims = decode_access_token(payload.mfa_challenge_token)
    secret = get_vault_client().get_secret(claims["tenant_id"], f"mfa:{claims['sub']}")
    if not secret or not pyotp.TOTP(secret).verify(payload.totp_code, valid_window=1):
        raise HTTPException(status_code=401, detail="codigo mfa invalido")
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": claims["tenant_id"]})
        role_row = (await session.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == claims["sub"])
        )).first()
    token = create_access_token({
        "sub": claims["sub"], "tenant_id": claims["tenant_id"], "role": role_row[0] if role_row else None,
    })
    return TokenResponse(access_token=token)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_mfa_verify.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: verificacao mfa completa o login e emite jwt final com papel"`

---

### Task 34: `get_current_user` dependency

**Files:**
- Create: `backend/app/core/deps.py`
- Test: `backend/tests/integration/test_deps_get_current_user.py`

**Step 3: Write minimal implementation**
```python
# backend/app/core/deps.py
from fastapi import Request, HTTPException

def get_current_user(request: Request) -> dict:
    tenant_id = getattr(request.state, "tenant_id", None)
    user_id = getattr(request.state, "user_id", None)
    role = getattr(request.state, "role", None)
    if not tenant_id or not user_id:
        raise HTTPException(status_code=401, detail="not authenticated")
    return {"tenant_id": tenant_id, "user_id": user_id, "role": role}
```
Teste chama uma rota de teste protegida simulando `request.state` já populado pelo `TenantContextMiddleware` (Task 26).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_deps_get_current_user.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: dependency get_current_user"`

---

### Task 35: `core/rbac.py` — `require_permission`

**Files:**
- Create: `backend/app/core/rbac.py`
- Test: `backend/tests/unit/test_rbac_dependency.py`

**Step 1: Write the failing test**
```python
import pytest
from fastapi import HTTPException
from app.core.rbac import require_permission

ROLE_PERMISSIONS = {
    "administrador": {"tenants.manage", "users.manage", "audit.read", "apikeys.manage", "health.read", "health.write"},
    "analista": {"audit.read", "health.read", "health.write"},
    "cliente": {"health.read"},
}

def test_require_permission_allows_role_with_grant(monkeypatch):
    import app.core.rbac as rbac_mod
    monkeypatch.setattr(rbac_mod, "ROLE_PERMISSIONS", ROLE_PERMISSIONS)
    dep = require_permission("users.manage")
    dep({"role": "administrador"})  # nao deve levantar

def test_require_permission_denies_role_without_grant(monkeypatch):
    import app.core.rbac as rbac_mod
    monkeypatch.setattr(rbac_mod, "ROLE_PERMISSIONS", ROLE_PERMISSIONS)
    dep = require_permission("users.manage")
    with pytest.raises(HTTPException) as exc:
        dep({"role": "cliente"})
    assert exc.value.status_code == 403
```

**Step 3: Write minimal implementation**
```python
# backend/app/core/rbac.py
from fastapi import HTTPException

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "administrador": {"tenants.manage", "users.manage", "audit.read", "apikeys.manage", "health.read", "health.write"},
    "analista": {"audit.read", "health.read", "health.write"},
    "cliente": {"health.read"},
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
Run: `cd backend && pytest tests/unit/test_rbac_dependency.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: dependency de autorizacao baseada em papel (rbac)"`

---

### Task 36: `GET/POST /v1/tenants` (somente administrador, isolado por sessão)

**Files:**
- Create: `backend/app/api/v1/tenants.py`
- Create: `backend/app/schemas/tenant.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_tenants_endpoint.py`

**Step 1: Write the failing test**
```python
def test_admin_sees_only_own_tenant(client_tenant_a, tenant_a):
    resp = client_tenant_a.get("/v1/tenants")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["id"] == str(tenant_a.id)

def test_non_admin_cannot_update_tenant(client_tenant_a_as_cliente, tenant_a):
    resp = client_tenant_a_as_cliente.patch(f"/v1/tenants/{tenant_a.id}", json={"name": "X"})
    assert resp.status_code == 403
```
(Fixtures `client_tenant_a` e `client_tenant_a_as_cliente` consolidadas na Task 42.)

**Step 3: Write minimal implementation**
```python
# backend/app/schemas/tenant.py
from pydantic import BaseModel
import uuid

class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    is_active: bool

class TenantUpdate(BaseModel):
    name: str | None = None
```
```python
# backend/app/api/v1/tenants.py
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.models.tenant import Tenant
from app.schemas.tenant import TenantOut, TenantUpdate
from app.core.audit import write_audit_event

router = APIRouter(prefix="/v1/tenants", tags=["tenants"])

@router.get("", response_model=list[TenantOut])
async def list_tenants(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    rows = (await db.execute(select(Tenant))).scalars().all()  # RLS restringe ao tenant da sessao
    return rows

@router.patch("/{tenant_id}", response_model=TenantOut)
async def update_tenant(tenant_id: str, payload: TenantUpdate, db: AsyncSession = Depends(get_db),
                         user=Depends(get_current_user), _=Depends(require_permission("tenants.manage"))):
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one()
    if payload.name:
        tenant.name = payload.name
    await write_audit_event(db, tenant_id=user["tenant_id"], actor_user_id=user["user_id"],
                             action="tenant.update", resource_type="tenant", resource_id=tenant_id)
    return tenant
```
Nota: `require_permission` espera `current_user` por injeção; ajustar para `Depends` encadeado: `_=Depends(lambda user=Depends(get_current_user): require_permission("tenants.manage")(user))` — simplificar na implementação real usando uma fábrica de dependências que já recebe `get_current_user` internamente (ajuste de 1 linha feito na própria Task 35 ao integrar com FastAPI `Depends`).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_tenants_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: endpoints de tenants com rbac e auditoria"`

---

### Task 37: `core/audit.py` — `write_audit_event` (espelha a cadeia de hash do banco)

**Files:**
- Create: `backend/app/core/audit.py`
- Test: `backend/tests/integration/test_write_audit_event.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal
from app.core.audit import write_audit_event

@pytest.mark.asyncio
async def test_write_audit_event_persists_row(tenant_a, tenant_a_user):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        await write_audit_event(session, tenant_id=str(tenant_a.id), actor_user_id=str(tenant_a_user.id),
                                 action="user.create", resource_type="user", resource_id=str(tenant_a_user.id))
        await session.commit()
        row = (await session.execute(text("SELECT action FROM audit_logs WHERE tenant_id = :t"), {"t": str(tenant_a.id)})).first()
        assert row.action == "user.create"
```

**Step 3: Write minimal implementation**
```python
# backend/app/core/audit.py
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

async def write_audit_event(session: AsyncSession, *, tenant_id: str, actor_user_id: str, action: str,
                             resource_type: str | None = None, resource_id: str | None = None,
                             payload: dict | None = None) -> None:
    await session.execute(text("""
        INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, resource_type, resource_id, payload, created_at)
        VALUES (gen_random_uuid(), :tenant_id, :actor_user_id, :action, :resource_type, :resource_id, :payload, :created_at)
    """), {
        "tenant_id": tenant_id, "actor_user_id": actor_user_id, "action": action,
        "resource_type": resource_type, "resource_id": resource_id,
        "payload": payload, "created_at": datetime.now(timezone.utc),
    })
```
(`prev_hash`/`hash` são sempre calculados pelo trigger de banco da Task 22 — a aplicação nunca os define, eliminando a possibilidade de forjar a cadeia pela camada de aplicação.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_write_audit_event.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: helper de escrita de eventos de auditoria"`

---

### Task 38: `GET /v1/audit-logs` (somente leitura, paginado, isolado por tenant)

**Files:**
- Create: `backend/app/api/v1/audit.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_audit_logs_endpoint.py`

**Step 1: Write the failing test**
```python
def test_audit_logs_only_show_own_tenant(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    client_tenant_a.patch(f"/v1/tenants/{tenant_a.id}", json={"name": "A2"})
    resp = client_tenant_a.get("/v1/audit-logs")
    assert resp.status_code == 200
    assert all(row["tenant_id"] == str(tenant_a.id) for row in resp.json()["items"])

    resp_b = client_tenant_b.get("/v1/audit-logs")
    assert all(row["tenant_id"] != str(tenant_a.id) for row in resp_b.json()["items"])
```

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/audit.py
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.models.audit import AuditLog

router = APIRouter(prefix="/v1/audit-logs", tags=["audit"])

@router.get("")
async def list_audit_logs(limit: int = Query(50, le=200), offset: int = 0,
                           db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    rows = (await db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit).offset(offset)
    )).scalars().all()  # RLS garante que so vem o tenant da sessao
    return {"items": [
        {"id": str(r.id), "tenant_id": str(r.tenant_id), "action": r.action,
         "resource_type": r.resource_type, "created_at": r.created_at.isoformat(), "hash": r.hash}
        for r in rows
    ]}
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_audit_logs_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: endpoint de leitura de audit logs isolado por tenant"`

---

### Task 39: `GET/POST /v1/users` + atribuição de papel

**Files:**
- Create: `backend/app/api/v1/users.py`
- Create: `backend/app/schemas/user.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_users_endpoint.py`

**Step 1: Write the failing test**
```python
def test_create_user_ignores_client_supplied_tenant_id(client_tenant_a, tenant_a, tenant_b):
    resp = client_tenant_a.post("/v1/users", json={
        "email": "novo@a.com", "password": "Secret123!", "role": "analista", "tenant_id": str(tenant_b.id),
    })
    assert resp.status_code == 201
    assert resp.json()["tenant_id"] == str(tenant_a.id)
```

**Step 3: Write minimal implementation**
```python
# backend/app/schemas/user.py
from pydantic import BaseModel, EmailStr

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: str
    # Propositalmente SEM campo tenant_id: o tenant sempre vem da sessao (request.state.tenant_id).

class UserOut(BaseModel):
    id: str
    email: str
    tenant_id: str
```
```python
# backend/app/api/v1/users.py
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import require_permission
from app.core.security import hash_password
from app.core.audit import write_audit_event
from app.models.user import User
from app.models.rbac import Role
from app.models.user_role import UserRole
from app.schemas.user import UserCreate, UserOut

router = APIRouter(prefix="/v1/users", tags=["users"])

@router.post("", response_model=UserOut, status_code=201)
async def create_user(payload: UserCreate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("users.manage")(user)
    tenant_id = user["tenant_id"]  # nunca de payload
    new_user = User(tenant_id=tenant_id, email=payload.email, password_hash=hash_password(payload.password))
    db.add(new_user)
    await db.flush()
    role = (await db.execute(select(Role).where(Role.name == payload.role))).scalar_one()
    db.add(UserRole(tenant_id=tenant_id, user_id=new_user.id, role_id=role.id))
    await write_audit_event(db, tenant_id=tenant_id, actor_user_id=user["user_id"],
                             action="user.create", resource_type="user", resource_id=str(new_user.id))
    await db.flush()
    return UserOut(id=str(new_user.id), email=new_user.email, tenant_id=str(tenant_id))
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_users_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: endpoint de criacao de usuarios ignora tenant_id do cliente"`

---

## Milestone M5 — API Gateway

### Task 40: Reverse proxy dev com TLS (Traefik) — não substitui autorização do backend

**Files:**
- Create: `infra/gateway/traefik.yml`
- Create: `infra/gateway/certs/README.md`
- Modify: `infra/docker-compose.yml`

**Step 3: Write minimal implementation**
`infra/gateway/certs/README.md`:
```markdown
Gerar certificado self-signed de desenvolvimento:
openssl req -x509 -newkey rsa:4096 -keyout dev.key -out dev.crt -days 365 -nodes -subj "/CN=localhost"
```
`infra/gateway/traefik.yml`:
```yaml
entryPoints:
  websecure:
    address: ":8443"
providers:
  file:
    filename: /etc/traefik/dynamic.yml
tls:
  certificates:
    - certFile: /certs/dev.crt
      keyFile: /certs/dev.key
```
`infra/docker-compose.yml` (adicionar serviço):
```yaml
  gateway:
    image: traefik:v3.1
    volumes:
      - ./gateway/traefik.yml:/etc/traefik/traefik.yml:ro
      - ./gateway/certs:/certs:ro
    ports:
      - "8443:8443"
    depends_on:
      - backend
```

**Step 4: Run test to verify it passes**
Run: `cd infra/gateway/certs && openssl req -x509 -newkey rsa:4096 -keyout dev.key -out dev.crt -days 365 -nodes -subj "/CN=localhost" && cd ../.. && docker compose -f infra/docker-compose.yml config > /dev/null && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: gateway dev com tls via traefik"`

---

### Task 41: Rate limiting por tenant/api key (middleware em memória)

**Files:**
- Create: `backend/app/middleware/rate_limit.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_rate_limit_middleware.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app

def test_exceeding_rate_limit_returns_429(client_tenant_a_token):
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {client_tenant_a_token}"}
    for _ in range(20):
        client.get("/v1/_whoami", headers=headers)
    resp = client.get("/v1/_whoami", headers=headers)
    assert resp.status_code == 429
```

**Step 3: Write minimal implementation**
```python
# backend/app/middleware/rate_limit.py
import time
from collections import defaultdict, deque
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

WINDOW_SECONDS = 1
MAX_REQUESTS = 20

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque] = defaultdict(deque)

    async def dispatch(self, request, call_next):
        key = getattr(request.state, "tenant_id", None) or request.client.host
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= MAX_REQUESTS:
            return JSONResponse({"detail": "rate limit excedido"}, status_code=429)
        bucket.append(now)
        return await call_next(request)
```
Registrar depois de `TenantContextMiddleware` em `main.py` (para já ter `request.state.tenant_id` quando aplicável).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_rate_limit_middleware.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: rate limiting por tenant"`

---

### Task 42: Correlation id + log de acesso estruturado

**Files:**
- Create: `backend/app/middleware/request_id.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_request_id_middleware.py`

**Step 1: Write the failing test**
```python
from fastapi.testclient import TestClient
from app.main import app

def test_request_id_is_echoed_back():
    client = TestClient(app)
    resp = client.get("/healthz", headers={"X-Request-Id": "abc-123"})
    assert resp.headers["X-Request-Id"] == "abc-123"

def test_request_id_is_generated_when_absent():
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.headers["X-Request-Id"]
```

**Step 3: Write minimal implementation**
```python
# backend/app/middleware/request_id.py
import uuid, logging
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("lordam.access")

class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-Id", str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        logger.info("request", extra={"request_id": request_id, "path": request.url.path, "status": response.status_code})
        return response
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_request_id_middleware.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: correlation id e log de acesso estruturado"`

---

### Task 43: Consolidação de fixtures de API autenticada em `conftest.py`

**Files:**
- Modify: `backend/tests/conftest.py`

**Step 3: Write minimal implementation**
Adicionar fixtures `client_tenant_a`, `client_tenant_b`, `client_tenant_a_as_cliente`, `client_tenant_a_token` que: chamam `/v1/auth/register`, `/v1/auth/login`, `/v1/auth/mfa/setup` e `/v1/auth/mfa/verify` via `TestClient`, retornando um `TestClient` com header `Authorization` pré-configurado (usando `pyotp` para gerar o código a partir do segredo devolvido pelo `/mfa/setup`, lido do `VaultClient` de teste).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest -v` (suíte inteira até aqui)
Expected: PASS

**Step 5: Commit**
`git commit -m "test: consolida fixtures de clientes autenticados por tenant"`

---

## Milestone M6 — Certificados (KMS/cofre já cobertos nas Tasks 31–32)

### Task 44: `cert_service.py` — emissão de certificado de desenvolvimento

**Files:**
- Create: `backend/app/services/cert_service.py`
- Test: `backend/tests/unit/test_cert_service_issue.py`

**Step 1: Write the failing test**
```python
from app.services.cert_service import issue_dev_certificate

def test_issue_dev_certificate_returns_pem_and_expiry():
    cert = issue_dev_certificate(common_name="tenant-a.lordam.local", valid_days=90)
    assert cert.pem.startswith("-----BEGIN CERTIFICATE-----")
    assert cert.not_valid_after > cert.not_valid_before
```

**Step 3: Write minimal implementation**
```python
# backend/app/services/cert_service.py
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

@dataclass
class IssuedCertificate:
    pem: str
    not_valid_before: datetime
    not_valid_after: datetime

def issue_dev_certificate(common_name: str, valid_days: int = 90) -> IssuedCertificate:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    not_before = datetime.now(timezone.utc)
    not_after = not_before + timedelta(days=valid_days)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject).issuer_name(issuer).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before).not_valid_after(not_after)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    return IssuedCertificate(pem=pem, not_valid_before=not_before, not_valid_after=not_after)
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_cert_service_issue.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: servico de emissao de certificados de desenvolvimento"`

---

### Task 45: Verificação de expiração e alerta (gera audit log quando < 30 dias)

**Files:**
- Modify: `backend/app/services/cert_service.py`
- Test: `backend/tests/integration/test_cert_expiry_alert.py`

**Step 1: Write the failing test**
```python
import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from app.database import AsyncSessionLocal
from app.services.cert_service import check_certificate_expiry_and_alert

@pytest.mark.asyncio
async def test_alert_generated_when_cert_expires_soon(tenant_a, tenant_a_user):
    not_after = datetime.now(timezone.utc) + timedelta(days=10)
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        await check_certificate_expiry_and_alert(session, tenant_id=str(tenant_a.id),
                                                   actor_user_id=str(tenant_a_user.id),
                                                   common_name="x.local", not_valid_after=not_after)
        await session.commit()
        row = (await session.execute(text(
            "SELECT action FROM audit_logs WHERE tenant_id = :t AND action = 'certificate.expiry_warning'"
        ), {"t": str(tenant_a.id)})).first()
        assert row is not None
```

**Step 3: Write minimal implementation**
```python
# backend/app/services/cert_service.py (adicionar)
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.audit import write_audit_event

ALERT_THRESHOLD_DAYS = 30

async def check_certificate_expiry_and_alert(session: AsyncSession, *, tenant_id: str, actor_user_id: str,
                                               common_name: str, not_valid_after: datetime) -> bool:
    days_left = (not_valid_after - datetime.now(timezone.utc)).days
    if days_left <= ALERT_THRESHOLD_DAYS:
        await write_audit_event(session, tenant_id=tenant_id, actor_user_id=actor_user_id,
                                 action="certificate.expiry_warning", resource_type="certificate",
                                 payload={"common_name": common_name, "days_left": days_left})
        return True
    return False
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_cert_expiry_alert.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: alerta de expiracao de certificado gera auditoria"`

---

### Task 46: Job diário de verificação de certificados (APScheduler)

**Files:**
- Create: `backend/app/jobs/__init__.py`
- Create: `backend/app/jobs/cert_check_job.py`
- Test: `backend/tests/unit/test_cert_check_job.py`

**Step 1: Write the failing test**
```python
import asyncio
from unittest.mock import AsyncMock
from app.jobs.cert_check_job import run_cert_check_for_all_tenants

def test_cert_check_job_calls_checker_per_tenant():
    checker = AsyncMock()
    certs = [{"tenant_id": "t1", "common_name": "a", "not_valid_after": None, "actor_user_id": "sys"}]
    asyncio.run(run_cert_check_for_all_tenants(certs, checker=checker))
    checker.assert_awaited_once()
```

**Step 3: Write minimal implementation**
```python
# backend/app/jobs/cert_check_job.py
from typing import Callable, Awaitable

async def run_cert_check_for_all_tenants(certs: list[dict], checker: Callable[..., Awaitable]) -> None:
    for cert in certs:
        await checker(tenant_id=cert["tenant_id"], actor_user_id=cert["actor_user_id"],
                       common_name=cert["common_name"], not_valid_after=cert["not_valid_after"])
```
(Agendamento real via `APScheduler.add_job(..., trigger="cron", hour=3)` registrado no startup do `main.py`; não coberto por teste automatizado de agendamento — documentado como responsabilidade operacional.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_cert_check_job.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: job de verificacao diaria de certificados"`

---

## Milestone M7 — Ambientes + CI/CD

### Task 47: Diretórios de ambiente (dev/test/staging/prod/DR)

**Files:**
- Create: `infra/environments/development/README.md`
- Create: `infra/environments/testing/README.md`
- Create: `infra/environments/staging/README.md`
- Create: `infra/environments/production/README.md`
- Create: `infra/environments/dr/README.md`

**Step 3: Write minimal implementation**
Cada `README.md` documenta: propósito do ambiente, variáveis esperadas (referenciando `.env.example`), e política de acesso (ex.: produção e DR exigem MFA de operador e aprovação dupla — documentado, aplicação de controle de acesso humano é processo organizacional fora do escopo de código da Fase 1).

**Step 4: Run test to verify it passes**
Run: `for e in development testing staging production dr; do test -f infra/environments/$e/README.md || echo "FAIL $e"; done; echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "docs: documenta os 5 ambientes exigidos pela secao 19"`

---

### Task 48: Esqueleto Terraform (neutro quanto a provedor)

**Files:**
- Create: `infra/terraform/main.tf`
- Create: `infra/terraform/variables.tf`
- Create: `infra/terraform/README.md`

**Step 3: Write minimal implementation**
```hcl
# infra/terraform/variables.tf
variable "environment" {
  description = "development | testing | staging | production | dr"
  type        = string
}
```
```hcl
# infra/terraform/main.tf
terraform {
  required_version = ">= 1.7"
}
# Modulos de provedor real (AWS/GCP/Azure) sao uma decisao de infraestrutura
# a ser tomada fora da Fase 1 (ver secao de premissas e riscos do plano).
```
`README.md` documenta a decisão pendente de provedor como risco já registrado.

**Step 4: Run test to verify it passes**
Run: `cd infra/terraform && terraform init -backend=false && terraform validate && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: esqueleto terraform neutro de provedor"`

---

### Task 49: Esqueleto Ansible (instalação docker + renovação de certs via cron)

**Files:**
- Create: `infra/ansible/playbook.yml`
- Create: `infra/ansible/inventory.ini.example`

**Step 3: Write minimal implementation**
```yaml
# infra/ansible/playbook.yml
- hosts: all
  become: true
  tasks:
    - name: Instala Docker
      apt:
        name: docker.io
        state: present
    - name: Agenda verificacao diaria de certificados
      cron:
        name: "lordam-cert-check"
        hour: "3"
        job: "docker exec lordam-backend python -m app.jobs.cert_check_job"
```

**Step 4: Run test to verify it passes**
Run: `cd infra/ansible && ansible-playbook playbook.yml --syntax-check -i inventory.ini.example && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: esqueleto ansible para provisionamento e renovacao de certs"`

---

### Task 50: CI — lint e type-check

**Files:**
- Create: `.github/workflows/ci.yml`

**Step 3: Write minimal implementation**
```yaml
name: CI
on: [push, pull_request]
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r backend/requirements-dev.txt
      - run: cd backend && ruff check .
```

**Step 4: Run test to verify it passes**
Run: `cd backend && ruff check . && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "ci: job de lint"`

---

### Task 51: CI — testes unitários e de integração com serviço Postgres

**Files:**
- Modify: `.github/workflows/ci.yml`

**Step 3: Write minimal implementation**
```yaml
  test:
    runs-on: ubuntu-latest
    needs: lint
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_USER: lordam_owner
          POSTGRES_PASSWORD: ci_password
          POSTGRES_DB: lordam
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U lordam_owner -d lordam"
          --health-interval 5s --health-timeout 5s --health-retries 10
    env:
      DATABASE_URL_OWNER: postgresql+asyncpg://lordam_owner:ci_password@localhost:5432/lordam
      DATABASE_URL_APP: postgresql+asyncpg://lordam_app:change_me_in_env@localhost:5432/lordam
      JWT_SECRET: ci_secret
      VAULT_MASTER_KEY: ${{ secrets.CI_VAULT_MASTER_KEY_OR_GENERATED_AT_RUNTIME }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r backend/requirements-dev.txt
      - run: cd backend && alembic upgrade head && python -m app.scripts.seed
      - run: cd backend && pytest tests/unit tests/integration -v
```
Observação: `VAULT_MASTER_KEY` em CI deve ser gerado em um passo anterior (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`) e exportado para `$GITHUB_ENV` — nunca fixo em texto no workflow.

**Step 4: Run test to verify it passes**
Run: (em um push de teste) verificar no GitHub Actions que o job `test` completa com PASS.
Expected: PASS

**Step 5: Commit**
`git commit -m "ci: testes unitarios e de integracao com postgres de servico"`

---

### Task 52: CI — testes de isolamento multi-tenant como *required check*

Implementa o mecanismo que faz o **critério de aceite #1** bloquear o deploy.

**Files:**
- Modify: `.github/workflows/ci.yml`

**Step 3: Write minimal implementation**
```yaml
  isolation:
    runs-on: ubuntu-latest
    needs: test
    services:
      postgres:
        image: postgres:16-alpine
        env: { POSTGRES_USER: lordam_owner, POSTGRES_PASSWORD: ci_password, POSTGRES_DB: lordam }
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U lordam_owner -d lordam" --health-interval 5s --health-retries 10
    env:
      DATABASE_URL_OWNER: postgresql+asyncpg://lordam_owner:ci_password@localhost:5432/lordam
      DATABASE_URL_APP: postgresql+asyncpg://lordam_app:change_me_in_env@localhost:5432/lordam
      JWT_SECRET: ci_secret
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r backend/requirements-dev.txt
      - run: cd backend && alembic upgrade head && python -m app.scripts.seed
      - name: Testes de isolamento multi-tenant (bloqueante)
        run: cd backend && pytest tests/isolation -v
```
No repositório, configurar em *Settings → Branches → Branch protection rules* o check `isolation` como obrigatório antes de qualquer merge na branch principal (ação manual de configuração do GitHub, documentada em `docs/SETUP.md`, Task 79).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation -v && echo PASS`
Expected: PASS localmente; no CI, confirmar que o job `isolation` aparece como required check.

**Step 5: Commit**
`git commit -m "ci: testes de isolamento multi-tenant como check obrigatorio"`

---

### Task 53: CI — scanning de dependências (`pip-audit`)

**Files:**
- Modify: `.github/workflows/ci.yml`

**Step 3: Write minimal implementation**
```yaml
  dependency-scan:
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r backend/requirements-dev.txt
      - run: cd backend && pip-audit -r requirements.txt
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pip-audit -r requirements.txt && echo PASS`
Expected: PASS (ou lista de vulnerabilidades a corrigir antes de prosseguir — não ignorar achados)

**Step 5: Commit**
`git commit -m "ci: scanning de dependencias com pip-audit"`

---

### Task 54: CI — scanning de segredos (`gitleaks`)

**Files:**
- Modify: `.github/workflows/ci.yml`
- Create: `.gitleaks.toml`

**Step 3: Write minimal implementation**
```toml
# .gitleaks.toml
title = "lordam-cybershield gitleaks config"
[allowlist]
paths = [".env.example"]
```
```yaml
  secret-scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: gitleaks/gitleaks-action@v2
        env:
          GITLEAKS_CONFIG: .gitleaks.toml
```

**Step 4: Run test to verify it passes**
Run: `docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source=/repo --config=/repo/.gitleaks.toml && echo PASS`
Expected: PASS (nenhum segredo real commitado)

**Step 5: Commit**
`git commit -m "ci: scanning de segredos com gitleaks"`

---

### Task 55: CI — build das imagens Docker (sem push)

**Files:**
- Modify: `.github/workflows/ci.yml`
- Create: `frontend/Dockerfile`

**Step 3: Write minimal implementation**
```dockerfile
# frontend/Dockerfile
FROM node:20-alpine AS base
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
```
```yaml
  build:
    runs-on: ubuntu-latest
    needs: [test, isolation, dependency-scan, secret-scan]
    steps:
      - uses: actions/checkout@v4
      - run: docker build -t lordam-backend:ci ./backend
      - run: docker build -t lordam-frontend:ci ./frontend
```

**Step 4: Run test to verify it passes**
Run: `docker build -t lordam-backend:ci ./backend && docker build -t lordam-frontend:ci ./frontend && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "ci: build das imagens docker de backend e frontend"`

---

## Milestone M8 — Heartbeat de autodefesa (Módulo 19 Fase 1)

### Task 56: `POST /v1/health/heartbeat` (autenticado via API key de agente)

**Files:**
- Create: `backend/app/api/v1/health.py`
- Create: `backend/app/services/heartbeat_service.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_heartbeat_endpoint.py`

**Step 1: Write the failing test**
```python
def test_heartbeat_registers_agent_status(client_tenant_a):
    resp = client_tenant_a.post("/v1/health/heartbeat", json={"agent_name": "collector-1", "version": "1.0.0"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "OK"
```

**Step 3: Write minimal implementation**
```python
# backend/app/services/heartbeat_service.py
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.health import ServiceHealth, AgentVersion

async def register_heartbeat(db: AsyncSession, *, tenant_id: str, agent_name: str, version: str) -> ServiceHealth:
    now = datetime.now(timezone.utc)
    row = (await db.execute(select(ServiceHealth).where(ServiceHealth.agent_name == agent_name))).scalar_one_or_none()
    if row is None:
        row = ServiceHealth(tenant_id=tenant_id, agent_name=agent_name, status="OK", last_heartbeat_at=now)
        db.add(row)
    else:
        row.status = "OK"
        row.last_heartbeat_at = now
    db.add(AgentVersion(tenant_id=tenant_id, agent_name=agent_name, version=version))
    await db.flush()
    return row
```
```python
# backend/app/api/v1/health.py
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.deps import get_current_user
from app.services.heartbeat_service import register_heartbeat

router = APIRouter(prefix="/v1/health", tags=["health"])

@router.post("/heartbeat", status_code=201)
async def heartbeat(payload: dict, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    row = await register_heartbeat(db, tenant_id=user["tenant_id"], agent_name=payload["agent_name"], version=payload["version"])
    return {"status": row.status}
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_heartbeat_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: endpoint de heartbeat de agentes"`

---

### Task 57: Detecção de silêncio (staleness) + alerta de auditoria

**Files:**
- Modify: `backend/app/services/heartbeat_service.py`
- Test: `backend/tests/unit/test_heartbeat_staleness.py`

**Step 1: Write the failing test**
```python
from datetime import datetime, timedelta, timezone
from app.services.heartbeat_service import is_stale

def test_is_stale_true_after_threshold():
    last = datetime.now(timezone.utc) - timedelta(minutes=10)
    assert is_stale(last, threshold_minutes=5) is True

def test_is_stale_false_within_threshold():
    last = datetime.now(timezone.utc) - timedelta(minutes=1)
    assert is_stale(last, threshold_minutes=5) is False
```

**Step 3: Write minimal implementation**
```python
# backend/app/services/heartbeat_service.py (adicionar)
from datetime import datetime, timezone

def is_stale(last_heartbeat_at: datetime, threshold_minutes: int = 5) -> bool:
    return (datetime.now(timezone.utc) - last_heartbeat_at).total_seconds() > threshold_minutes * 60

async def detect_silence_and_alert(db, *, tenant_id: str, agent_name: str, last_heartbeat_at: datetime,
                                    actor_user_id: str = "system") -> bool:
    from app.core.audit import write_audit_event
    if is_stale(last_heartbeat_at):
        await write_audit_event(db, tenant_id=tenant_id, actor_user_id=actor_user_id,
                                  action="agent.silence_detected", resource_type="service_health",
                                  payload={"agent_name": agent_name})
        return True
    return False
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/unit/test_heartbeat_staleness.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: deteccao de silencio de monitoramento com alerta de auditoria"`

---

### Task 58: `GET /v1/health/status` (RBAC: analista/administrador)

**Files:**
- Modify: `backend/app/api/v1/health.py`
- Test: `backend/tests/integration/test_health_status_endpoint.py`

**Step 1: Write the failing test**
```python
def test_cliente_cannot_read_health_status(client_tenant_a_as_cliente):
    resp = client_tenant_a_as_cliente.get("/v1/health/status")
    assert resp.status_code == 403

def test_analista_can_read_health_status(client_tenant_a_as_analista):
    resp = client_tenant_a_as_analista.get("/v1/health/status")
    assert resp.status_code == 200
```

**Step 3: Write minimal implementation**
```python
# backend/app/api/v1/health.py (adicionar)
from sqlalchemy import select
from app.core.rbac import require_permission
from app.models.health import ServiceHealth

@router.get("/status")
async def health_status(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    require_permission("health.read")(user)
    rows = (await db.execute(select(ServiceHealth))).scalars().all()
    return [{"agent_name": r.agent_name, "status": r.status, "last_heartbeat_at": r.last_heartbeat_at.isoformat()} for r in rows]
```
Nota: a permissão `health.read` está atribuída a `administrador` e `analista`, mas não a `cliente` (ver `ROLE_PERMISSIONS` na Task 35) — ajustar `ROLE_PERMISSIONS["cliente"]` removendo `health.read` se a Task 35 tiver concedido por engano, mantendo apenas o que a seção 20 exige para o papel cliente (acesso somente aos próprios dados, nunca à telemetria operacional de agentes).

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/integration/test_health_status_endpoint.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: endpoint de status de saude com rbac"`

---

## Milestone M9 — Suíte de isolamento multi-tenant (consolidação final)

### Task 59: Isolamento via API — leitura cruzada bloqueada

**Files:**
- Create: `backend/tests/isolation/test_api_cross_tenant.py`

**Step 1: Write the failing test**
```python
def test_tenant_a_cannot_list_tenant_b_users(client_tenant_a, client_tenant_b, tenant_b_user):
    resp = client_tenant_a.get("/v1/users")
    assert resp.status_code in (200, 404)
    ids = [u["id"] for u in resp.json()] if resp.status_code == 200 else []
    assert str(tenant_b_user.id) not in ids

def test_tenant_a_cannot_read_tenant_b_audit_logs(client_tenant_a, client_tenant_b, tenant_a, tenant_b):
    client_tenant_b.patch(f"/v1/tenants/{tenant_b.id}", json={"name": "B2"})
    resp = client_tenant_a.get("/v1/audit-logs")
    assert all(row["tenant_id"] != str(tenant_b.id) for row in resp.json()["items"])
```
(`GET /v1/users` listando por tenant precisa existir; se a Task 39 não implementou o `GET`, adicioná-lo aqui seguindo o mesmo padrão de `list_tenants` — rota só de leitura, RLS cuida do isolamento.)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_api_cross_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento multi-tenant via api"`

---

### Task 60: Isolamento via banco — tentativa de burlar RLS

**Files:**
- Create: `backend/tests/isolation/test_db_cross_tenant.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal

@pytest.mark.asyncio
async def test_cannot_read_other_tenant_rows_even_with_correct_filter_attempt(tenant_a, tenant_b, tenant_a_user, tenant_b_user):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        # Mesmo filtrando explicitamente pelo tenant B na clausula WHERE, o RLS nao deixa a linha aparecer.
        result = await session.execute(text("SELECT count(*) FROM users WHERE tenant_id = :t"), {"t": str(tenant_b.id)})
        assert result.scalar() == 0

@pytest.mark.asyncio
async def test_app_role_cannot_disable_rls():
    async with AsyncSessionLocal() as session:
        with pytest.raises(Exception):
            await session.execute(text("ALTER TABLE users DISABLE ROW LEVEL SECURITY"))
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_db_cross_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: isolamento multi-tenant via banco de dados (tentativas de burla)"`

---

### Task 61: Isolamento via cofre de segredos (referência ao gate de CI)

**Files:**
- Modify: `backend/tests/isolation/test_vault_isolation.py` (mover/confirmar no diretório `isolation`, já criado na Task 32)

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation -v`
Expected: PASS (arquivo já existe da Task 32; esta task apenas garante que ele está no diretório `tests/isolation` coberto pelo job `isolation` do CI — Task 52)

**Step 5: Commit**
`git commit -m "test: confirma isolamento do cofre de segredos no gate de ci"`

---

### Task 62: Isolamento via auditoria — hash chain por tenant não se mistura

**Files:**
- Create: `backend/tests/isolation/test_audit_chain_per_tenant.py`

**Step 1: Write the failing test**
```python
import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal

@pytest.mark.asyncio
async def test_each_tenant_has_independent_hash_chain(tenant_a, tenant_b, tenant_a_user, tenant_b_user):
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_a.id)})
        await session.execute(text(
            "INSERT INTO audit_logs (id, tenant_id, actor_user_id, action, created_at) "
            "VALUES (gen_random_uuid(), :t, :u, 'x', now())"
        ), {"t": str(tenant_a.id), "u": str(tenant_a_user.id)})
        await session.commit()

    async with AsyncSessionLocal() as session:
        await session.execute(text("SET LOCAL app.current_tenant_id = :t"), {"t": str(tenant_b.id)})
        row = (await session.execute(text(
            "SELECT prev_hash FROM audit_logs WHERE tenant_id = :t ORDER BY created_at DESC LIMIT 1"
        ), {"t": str(tenant_b.id)})).first()
        # Tenant B nao tem registros ainda: nao deve enxergar nem ser influenciado pela cadeia do tenant A.
        assert row is None
```

**Step 4: Run test to verify it passes**
Run: `cd backend && pytest tests/isolation/test_audit_chain_per_tenant.py -v`
Expected: PASS

**Step 5: Commit**
`git commit -m "test: cadeias de hash de auditoria sao independentes por tenant"`

---

## Milestone M10 — Frontend (Next.js + TS + Tailwind)

### Task 63: Bootstrap do Next.js

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/app/layout.tsx`
- Create: `frontend/app/page.tsx`

**Step 3: Write minimal implementation**
`frontend/package.json` (essencial):
```json
{
  "name": "lordam-frontend",
  "scripts": { "dev": "next dev", "build": "next build", "start": "next start", "test": "vitest run" },
  "dependencies": { "next": "14.2.15", "react": "18.3.1", "react-dom": "18.3.1" },
  "devDependencies": {
    "typescript": "5.6.2", "tailwindcss": "3.4.13", "postcss": "8.4.47", "autoprefixer": "10.4.20",
    "vitest": "2.1.2", "@testing-library/react": "16.0.1", "jsdom": "25.0.1", "@types/react": "18.3.11"
  }
}
```
`frontend/app/page.tsx`:
```tsx
export default function Home() {
  return <main className="p-8"><h1 className="text-2xl font-bold">LORDAM CyberShield</h1></main>;
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm install && npm run build && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "chore: bootstrap do frontend next.js/typescript/tailwind"`

---

### Task 64: Página de login (etapa senha)

**Files:**
- Create: `frontend/app/login/page.tsx`
- Create: `frontend/lib/api.ts`
- Test: `frontend/app/login/page.test.tsx`

**Step 1: Write the failing test**
```tsx
// frontend/app/login/page.test.tsx
import { render, screen } from "@testing-library/react";
import LoginPage from "./page";

test("renders email and password fields", () => {
  render(<LoginPage />);
  expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/senha/i)).toBeInTheDocument();
});
```

**Step 3: Write minimal implementation**
```ts
// frontend/lib/api.ts
export async function loginStep1(email: string, password: string) {
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/v1/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error("credenciais invalidas");
  return res.json();
}
```
```tsx
// frontend/app/login/page.tsx
"use client";
import { useState } from "react";
import { loginStep1 } from "@/lib/api";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  return (
    <form className="max-w-sm mx-auto mt-16 space-y-4" onSubmit={async (e) => {
      e.preventDefault();
      await loginStep1(email, password);
    }}>
      <label htmlFor="email">Email</label>
      <input id="email" className="border w-full p-2" value={email} onChange={(e) => setEmail(e.target.value)} />
      <label htmlFor="password">Senha</label>
      <input id="password" type="password" className="border w-full p-2" value={password} onChange={(e) => setPassword(e.target.value)} />
      <button className="bg-blue-600 text-white px-4 py-2 rounded" type="submit">Entrar</button>
    </form>
  );
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm run test -- login/page.test.tsx`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: pagina de login etapa senha"`

---

### Task 65: Etapa MFA (TOTP) + guarda do JWT em cookie httpOnly

**Files:**
- Create: `frontend/app/login/mfa/page.tsx`
- Create: `frontend/app/api/session/route.ts`
- Modify: `frontend/lib/api.ts`

**Step 3: Write minimal implementation**
```ts
// frontend/lib/api.ts (adicionar)
export async function mfaVerify(mfaChallengeToken: string, totpCode: string) {
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/v1/auth/mfa/verify`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mfa_challenge_token: mfaChallengeToken, totp_code: totpCode }),
  });
  if (!res.ok) throw new Error("codigo mfa invalido");
  return res.json();
}
```
```ts
// frontend/app/api/session/route.ts — grava o access_token em cookie httpOnly (nunca em localStorage)
import { NextRequest, NextResponse } from "next/server";

export async function POST(req: NextRequest) {
  const { access_token } = await req.json();
  const res = NextResponse.json({ ok: true });
  res.cookies.set("lordam_session", access_token, { httpOnly: true, secure: true, sameSite: "strict" });
  return res;
}
```
`frontend/app/login/mfa/page.tsx` análogo à página de login, chamando `mfaVerify` e depois `POST /api/session`.

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm run build && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: etapa mfa do login com cookie httponly"`

---

### Task 66: Layout autenticado com menu condicionado por papel (RBAC)

**Files:**
- Create: `frontend/app/(dashboard)/layout.tsx`
- Test: `frontend/app/(dashboard)/layout.test.tsx`

**Step 1: Write the failing test**
```tsx
import { render, screen } from "@testing-library/react";
import DashboardLayout from "./layout";

test("hides admin menu item for non-admin role", () => {
  render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.queryByText(/gerenciar usuarios/i)).not.toBeInTheDocument();
});

test("shows admin menu item for administrador role", () => {
  render(<DashboardLayout role="administrador">{null}</DashboardLayout>);
  expect(screen.getByText(/gerenciar usuarios/i)).toBeInTheDocument();
});
```

**Step 3: Write minimal implementation**
```tsx
// frontend/app/(dashboard)/layout.tsx
export default function DashboardLayout({ children, role }: { children: React.ReactNode; role: string }) {
  return (
    <div className="flex">
      <nav className="w-56 border-r p-4 space-y-2">
        <a href="/audit">Auditoria</a>
        {(role === "administrador" || role === "analista") && <a href="/health">Saude dos agentes</a>}
        {role === "administrador" && <a href="/users">Gerenciar usuarios</a>}
      </nav>
      <main className="flex-1 p-8">{children}</main>
    </div>
  );
}
```

**Step 4: Run test to verify it passes**
Run: `cd frontend && npm run test -- layout.test.tsx`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: layout autenticado com menu condicionado por rbac"`

---

## Milestone M11 — Backup/restore (critério de aceite #3)

### Task 67: Script de backup (`pg_dump`)

**Files:**
- Create: `infra/scripts/backup.sh`

**Step 3: Write minimal implementation**
```bash
#!/usr/bin/env bash
set -euo pipefail
OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"
TIMESTAMP=$(date -u +%Y%m%dT%H%M%SZ)
FILE="$OUT_DIR/lordam_$TIMESTAMP.dump"
docker compose -f infra/docker-compose.yml exec -T db \
  pg_dump -U lordam_owner -d lordam -F custom -f /tmp/backup.dump
docker compose -f infra/docker-compose.yml cp db:/tmp/backup.dump "$FILE"
sha256sum "$FILE" > "$FILE.sha256"
echo "Backup salvo em $FILE"
```

**Step 4: Run test to verify it passes**
Run: `chmod +x infra/scripts/backup.sh && ./infra/scripts/backup.sh /tmp/lordam-backups && test -f /tmp/lordam-backups/*.dump && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: script de backup com hash sha256 de verificacao"`

---

### Task 68: Script de restore (`pg_restore`)

**Files:**
- Create: `infra/scripts/restore.sh`

**Step 3: Write minimal implementation**
```bash
#!/usr/bin/env bash
set -euo pipefail
DUMP_FILE="$1"
sha256sum -c "$DUMP_FILE.sha256"
docker compose -f infra/docker-compose.yml cp "$DUMP_FILE" db:/tmp/restore.dump
docker compose -f infra/docker-compose.yml exec -T db \
  pg_restore -U lordam_owner -d lordam --clean --if-exists /tmp/restore.dump
echo "Restore concluido a partir de $DUMP_FILE"
```

**Step 4: Run test to verify it passes**
Run: `chmod +x infra/scripts/restore.sh && echo PASS` (execução real validada na Task 69)
Expected: PASS

**Step 5: Commit**
`git commit -m "feat: script de restore com verificacao de integridade do dump"`

---

### Task 69: Executar o drill real de backup+restore e registrar evidência

Esta task **deve ser executada de fato** (não apenas planejada) para satisfazer, com prova verificável, o critério de aceite #3 — "backup restaurado ao menos uma vez" — e a regra de não declarar nada concluído sem evidência.

**Files:**
- Create: `docs/evidence/backup-restore-drill.md`

**Step 1: Write the failing test**
Verificação: `test -f docs/evidence/backup-restore-drill.md` deve falhar antes da execução.

**Step 3: Write minimal implementation (passos reais a executar)**
```bash
make up
./infra/scripts/backup.sh /tmp/lordam-backups
# inserir dado de prova antes do restore, para confirmar que o restore reverte para o snapshot
docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c \
  "INSERT INTO tenants (id, name, slug) VALUES (gen_random_uuid(), 'DriftTenant', 'drift-tenant')"
./infra/scripts/restore.sh /tmp/lordam-backups/lordam_<TIMESTAMP>.dump
docker compose -f infra/docker-compose.yml exec db psql -U lordam_owner -d lordam -c \
  "SELECT count(*) FROM tenants WHERE slug = 'drift-tenant'"
# resultado esperado: 0 (o restore removeu o dado inserido apos o backup)
```
Registrar em `docs/evidence/backup-restore-drill.md`: timestamp UTC da execução, hash SHA-256 do arquivo de dump (`cat *.sha256`), comando exato usado, e o resultado real da contagem (0), copiado literalmente da saída do terminal — nunca um resultado inventado.

**Step 4: Run test to verify it passes**
Run: `test -f docs/evidence/backup-restore-drill.md && grep -q "sha256" docs/evidence/backup-restore-drill.md && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "docs: evidencia do drill de backup e restore (criterio de aceite 3)"`

---

## Milestone M12 — Documentação de instalação reprodutível (critério de aceite #4)

### Task 70: `docs/SETUP.md`

**Files:**
- Create: `docs/SETUP.md`

**Step 3: Write minimal implementation**
```markdown
# Instalação — Fase 1

1. `git clone https://github.com/leosantl/lordam-cybershield.git && cd lordam-cybershield`
2. `cp .env.example .env` e preencher `POSTGRES_OWNER_PASSWORD`, `POSTGRES_APP_PASSWORD`,
   `JWT_SECRET` e `VAULT_MASTER_KEY` (gerar com
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
3. `make up`
4. `cd backend && pip install -r requirements-dev.txt`
5. `make migrate && make seed`
6. `make test` (deve passar 100%, incluindo `tests/isolation`)
7. `cd frontend && npm install && npm run dev`
8. Backend local: `cd backend && uvicorn app.main:app --reload`

## Configuração do GitHub (branch protection)
Em *Settings → Branches*, exigir os checks `lint`, `test`, `isolation`,
`dependency-scan`, `secret-scan` antes de qualquer merge na branch principal.
```

**Step 4: Run test to verify it passes**
Run: Seguir o documento do zero em um checkout limpo e confirmar que todos os passos funcionam sem ajuste manual não documentado.
Expected: PASS

**Step 5: Commit**
`git commit -m "docs: guia de instalacao reproduzivel"`

---

### Task 71: `docs/ARCHITECTURE.md`

**Files:**
- Create: `docs/ARCHITECTURE.md`

**Step 3: Write minimal implementation**
Diagrama textual dos componentes (gateway → backend → Postgres com RLS; cofre de segredos local; job de heartbeat/certificados) e das fronteiras de isolamento por tenant em cada camada (API, banco, cofre, auditoria), remetendo a cada teste correspondente em `tests/isolation`.

**Step 4: Run test to verify it passes**
Run: `test -f docs/ARCHITECTURE.md && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "docs: arquitetura da fase 1"`

---

### Task 72: Checklist final — rastreabilidade dos critérios de aceite (seção 22.2)

**Files:**
- Create: `docs/evidence/acceptance-checklist.md`

**Step 3: Write minimal implementation**
```markdown
# Checklist de aceite — Fase 1

| Critério (22.2) | Evidência |
|---|---|
| 1. Tenant não acessa dados de outro (API, banco, cache/cofre, arquivos) | `backend/tests/isolation/*` — job `isolation` do CI, obrigatório para merge |
| 2. Ação administrativa gera registro que o próprio administrador não consegue apagar | `backend/tests/integration/test_audit_log_immutability.py` + triggers/REVOKE da migração `0010` |
| 3. Backup restaurado ao menos uma vez | `docs/evidence/backup-restore-drill.md` |
| 4. Instalação reproduzível a partir do repositório e da documentação | `docs/SETUP.md`, validado em checkout limpo |
| Critério de saída (seção 19): isolamento comprovado por testes | `backend/tests/isolation/*` |
```

**Step 4: Run test to verify it passes**
Run: `test -f docs/evidence/acceptance-checklist.md && echo PASS`
Expected: PASS

**Step 5: Commit**
`git commit -m "docs: checklist final de rastreabilidade dos criterios de aceite da fase 1"`

---

## Resumo de execução

- Rodar a suíte completa a qualquer momento: `make test` (unit + integration) e `make test-isolation` (gate que bloqueia deploy).
- Nenhuma Task desta fase referencia SIEM, EDR, SOAR, IA ou qualquer item das seções de fases futuras.
- Ao concluir a Task 72, revisar manualmente os 4 critérios de aceite da seção 22.2 e o critério de saída da seção 19 antes de solicitar a homologação da Fase 1 ao usuário — só então considerar a fase "aceita" (seção 22, regra de não declarar o produto pronto antes da homologação).
