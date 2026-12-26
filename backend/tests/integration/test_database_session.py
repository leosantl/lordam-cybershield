import pytest
from sqlalchemy import text
from app.database import AsyncSessionLocal


@pytest.mark.asyncio
async def test_session_executes_query():
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar() == 1
