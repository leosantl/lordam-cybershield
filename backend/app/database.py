# backend/app/database.py
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from app.config import get_settings

engine_app = create_async_engine(get_settings().database_url_app, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine_app, expire_on_commit=False, class_=AsyncSession)


async def check_db_connection() -> None:
    async with engine_app.connect() as conn:
        await conn.execute(text("SELECT 1"))
