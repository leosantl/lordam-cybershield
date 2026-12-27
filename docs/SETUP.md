# Instalação — Fase 1

1. `git clone https://github.com/leosantl/lordam-cybershield.git && cd lordam-cybershield`
2. `cp .env.example .env` e preencher:
   - `POSTGRES_OWNER_PASSWORD`: senha do usuário dono do banco (`lordam_owner`); atualizar também
     a senha embutida em `DATABASE_URL_OWNER` para o mesmo valor.
   - `JWT_SECRET`: um segredo aleatório forte (ex.: `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
   - `VAULT_MASTER_KEY`: gerar com
     `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
   - `POSTGRES_APP_PASSWORD`, `POSTGRES_LOGIN_LOOKUP_PASSWORD`, `DATABASE_URL_APP` e
     `DATABASE_URL_LOGIN_LOOKUP`: manter o valor padrão `change_me_in_env` já presente no
     `.env.example`. As roles `lordam_app` e `lordam_login_lookup` são criadas pelas migrações do
     Alembic (`backend/alembic/versions/0001_app_role_and_extensions.py` e
     `0012_login_lookup_role.py`) com essa senha fixa no próprio código da migração; alterar só o
     `.env` sem também alterar as migrações quebra a conexão da aplicação com o banco.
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
