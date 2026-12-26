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
