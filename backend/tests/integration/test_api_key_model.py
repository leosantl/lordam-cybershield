import hashlib
import uuid

import pytest
from sqlalchemy import select, inspect, text
from sqlalchemy.exc import IntegrityError
from app.database import AsyncSessionLocal
from app.models.tenant import Tenant
from app.models.api_key import ApiKey


def _fake_key_hash(raw: str) -> str:
    # Nunca persistimos/afirmamos a chave em texto puro -- apenas seu hash.
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@pytest.mark.asyncio
async def test_api_key_table_roundtrip():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-api-key-test")
        session.add(t)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        key_hash = _fake_key_hash("fake-raw-key-roundtrip")
        ak = ApiKey(tenant_id=t.id, name="CI pipeline", key_hash=key_hash)
        session.add(ak)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        got = (
            await session.execute(select(ApiKey).where(ApiKey.tenant_id == t.id))
        ).scalar_one()
        assert got.tenant_id == t.id
        assert got.name == "CI pipeline"
        assert got.key_hash == key_hash
        assert got.is_active is True
        assert got.expires_at is None


@pytest.mark.asyncio
async def test_api_key_model_has_no_plaintext_key_column():
    mapper = inspect(ApiKey)
    column_names = {c.key for c in mapper.columns}

    assert "key_hash" in column_names
    assert "key" not in column_names
    assert "raw_key" not in column_names
    assert not hasattr(ApiKey, "raw_key")
    assert not hasattr(ApiKey, "plaintext_key")


@pytest.mark.asyncio
async def test_api_key_hash_must_be_unique():
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        t = Tenant(id=tid, name="Acme", slug="acme-api-key-unique-test")
        session.add(t)
        await session.commit()

        key_hash = _fake_key_hash("fake-raw-key-unique")

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        ak1 = ApiKey(tenant_id=t.id, name="Key 1", key_hash=key_hash)
        session.add(ak1)
        await session.commit()

        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": str(tid)})
        ak2 = ApiKey(tenant_id=t.id, name="Key 2", key_hash=key_hash)
        session.add(ak2)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()
