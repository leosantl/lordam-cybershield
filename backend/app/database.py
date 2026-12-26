# backend/app/database.py
from fastapi import Request
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from sqlalchemy import text as _text
from sqlalchemy.pool import NullPool
from app.config import get_settings

engine_app = create_async_engine(get_settings().database_url_app, poolclass=NullPool)
AsyncSessionLocal = async_sessionmaker(engine_app, expire_on_commit=False, class_=AsyncSession)

# Conexao com a role "owner" (lordam_owner, superusuario do container Postgres
# -- ver POSTGRES_USER em infra/docker-compose.yml). Usada SOMENTE pela Task 30
# (login etapa 1) para a busca de usuario por e-mail quando o tenant_id ainda
# nao e conhecido: ver comentario detalhado em app/api/v1/auth.py::login.
# Nenhuma outra rota de negocio deve usar esta conexao.
engine_owner = create_async_engine(
    get_settings().database_url_owner or get_settings().database_url_app, poolclass=NullPool
)


async def check_db_connection() -> None:
    async with engine_app.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def get_db(request: Request):
    # Nota: o plano (Task 27) usa `SET LOCAL app.current_tenant_id = :tid`,
    # mas SET/SET LOCAL nao aceita bind parameters no Postgres. Usamos
    # `SELECT set_config(...)`, que e equivalente (dura so a transacao
    # atual) mas aceita bind parameters -- mesmo ajuste ja aplicado nas
    # Tasks 22/23/24 (ver tests/conftest.py).
    async with AsyncSessionLocal() as session:
        tenant_id = getattr(request.state, "tenant_id", None)
        if tenant_id:
            await session.execute(
                _text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(tenant_id)},
            )
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
