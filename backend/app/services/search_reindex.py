# backend/app/services/search_reindex.py
#
# Reconstroi o indice de busca do SIEM a partir do Postgres (a fonte dos
# dados). O indice do OpenSearch nao entra no backup: sem isto, a busca
# voltava vazia depois de uma restauracao.
import asyncio

from opensearchpy.helpers import bulk
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.services.opensearch_client import get_opensearch_client
from app.services.tenant_lookup_service import list_active_tenant_ids

_BATCH = 1000
# (origem no indice, consulta paginada por id)
_SOURCES = (
    ("security", text(
        "SELECT id, event_type, ip_address, detail, created_at FROM security_events "
        "WHERE tenant_id = :t AND id > :after ORDER BY id LIMIT :n"
    )),
    ("audit", text(
        "SELECT id, action, resource_type, resource_id, created_at FROM audit_logs "
        "WHERE tenant_id = :t AND id > :after ORDER BY id LIMIT :n"
    )),
)


def _document(row, *, tenant_id: str, source: str) -> dict:
    body = dict(row._mapping)
    event_id = str(body.pop("id"))
    body["created_at"] = body["created_at"].isoformat()
    return {
        "_index": f"siem-{tenant_id}", "_id": event_id,
        "_source": {**body, "source": source, "tenant_id": tenant_id},
    }


async def reindex_tenant(tenant_id: str) -> int:
    client = get_opensearch_client()
    # Recria do zero: documentos gravados em tempo real tem outro _id, e
    # reindexar por cima duplicaria cada evento.
    await asyncio.to_thread(client.indices.delete, index=f"siem-{tenant_id}", ignore=[404])
    total = 0
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": tenant_id})
        for source, query in _SOURCES:
            after = "00000000-0000-0000-0000-000000000000"
            while True:
                rows = (await session.execute(
                    query, {"t": tenant_id, "after": after, "n": _BATCH}
                )).all()
                if not rows:
                    break
                after = str(rows[-1].id)
                docs = [_document(r, tenant_id=tenant_id, source=source) for r in rows]
                await asyncio.to_thread(bulk, client, docs, refresh=True)
                total += len(docs)
    return total


async def reindex_all() -> int:
    total = 0
    for tenant_id in await list_active_tenant_ids():
        total += await reindex_tenant(tenant_id)
    return total
