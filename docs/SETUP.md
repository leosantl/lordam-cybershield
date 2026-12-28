# Instalação — Fase 1

1. `git clone https://github.com/leosantl/lordam-cybershield.git && cd lordam-cybershield`
2. `cp .env.example .env` e preencher:
   - `POSTGRES_OWNER_PASSWORD`: senha do usuário dono do banco (`lordam_owner`); atualizar também
     a senha embutida em `DATABASE_URL_OWNER` para o mesmo valor.
   - `JWT_SECRET`: um segredo aleatório forte (ex.: `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
   - `VAULT_MASTER_KEY`: gerar com
     `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
   - `POSTGRES_APP_PASSWORD` e `POSTGRES_LOGIN_LOOKUP_PASSWORD`: senhas das roles `lordam_app` e
     `lordam_login_lookup`, lidas (via `os.environ`, não via o arquivo `.env` diretamente) pelas
     revisões do Alembic (`backend/alembic/versions/0001_app_role_and_extensions.py`,
     `0012_login_lookup_role.py` e `0013_rotate_role_passwords_from_env.py`). Já podem ser
     preenchidas com valores reais — a senha embutida em `DATABASE_URL_APP` precisa ser igual a
     `POSTGRES_APP_PASSWORD`, e a senha embutida em `DATABASE_URL_LOGIN_LOOKUP` precisa ser igual a
     `POSTGRES_LOGIN_LOOKUP_PASSWORD` (mesmo raciocínio já aplicado a `POSTGRES_OWNER_PASSWORD`/
     `DATABASE_URL_OWNER` acima). Como essas duas variáveis são lidas direto do ambiente do
     processo (o mesmo padrão usado pelo CI, que as define em `env:` do workflow), exporte-as no
     shell antes de rodar `make migrate` — ex.: `export $(grep -v '^#' .env | xargs)` — para que
     `alembic upgrade head` (incluindo a revisão 0013) de fato aplique/rotacione a senha das roles
     no banco para o valor definido nessas variáveis.
3. `make up`
4. `cd backend && python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt`
   (requer Python 3.12: `asyncpg==0.29.0` não tem wheel pré-compilada para Python 3.13 e a
   compilação a partir do código-fonte falha nessa versão).
5. Com a venv do passo 4 ativada: `make migrate && make seed`
6. Com a venv do passo 4 ativada: `make test` (deve passar 100%, incluindo `tests/isolation`)
7. `cd frontend && npm install && npm run dev`
8. Backend local (com a venv ativada): `cd backend && uvicorn app.main:app --reload`

## Configuração do GitHub (branch protection)
Em *Settings → Branches*, exigir os checks `lint`, `test`, `isolation`,
`dependency-scan`, `secret-scan` antes de qualquer merge na branch principal.

---

Validado de ponta a ponta em um checkout limpo (clone separado, sem tocar no
ambiente de desenvolvimento principal): `make up`, `alembic upgrade head`
(12 revisões), `python -m app.scripts.seed`, `pytest -q` (79 passed) e
`uvicorn app.main:app` respondendo `200` em `/docs` — todos executados de
fato, não apenas descritos.
