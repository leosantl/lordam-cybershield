# backend/app/services/opensearch_client.py
import asyncio
import logging
from datetime import datetime
from functools import lru_cache

from opensearchpy import OpenSearch
from opensearchpy.exceptions import NotFoundError, OpenSearchException

from app.config import get_settings

logger = logging.getLogger("lordam.opensearch")

# Mantem referencia as tasks fire-and-forget em voo para que o garbage
# collector do asyncio nunca as colete antes de terminarem (risco conhecido
# e documentado de asyncio.create_task).
_background_tasks: set[asyncio.Task] = set()


class OpenSearchUnavailableError(Exception):
    pass


@lru_cache
def get_opensearch_client() -> OpenSearch:
    settings = get_settings()
    return OpenSearch(
        hosts=[settings.opensearch_url],
        http_auth=(settings.opensearch_username, settings.opensearch_password),
        use_ssl=settings.opensearch_url.startswith("https"),
        verify_certs=False,
    )


def _tenant_index_name(tenant_id: str) -> str:
    # Um indice por tenant (deny-by-default, mesma filosofia do RLS no
    # Postgres): uma query que nao nomeia o indice certo simplesmente nao
    # retorna nada.
    return f"siem-{tenant_id}"


def index_event_sync(tenant_id: str, source: str, event: dict) -> None:
    client = get_opensearch_client()
    client.index(index=_tenant_index_name(tenant_id), body={**event, "source": source, "tenant_id": tenant_id})


async def index_event_async(tenant_id: str, source: str, event: dict) -> None:
    # Best-effort: nunca bloqueia a resposta HTTP principal (chamadora so
    # agenda via fire_and_forget_index) e nunca propaga falha -- se o
    # OpenSearch estiver fora do ar, so loga e segue.
    try:
        await asyncio.to_thread(index_event_sync, tenant_id, source, event)
    except Exception:
        logger.exception("falha ao indexar evento no opensearch (tenant=%s, source=%s)", tenant_id, source)


def fire_and_forget_index(tenant_id: str, source: str, event: dict) -> None:
    task = asyncio.create_task(index_event_async(tenant_id, source, event))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def search_tenant_events(*, tenant_id: str, date_from=None, date_to=None,
                                 event_type: str | None = None, q: str | None = None,
                                 limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    def _do_search():
        must: list[dict] = []
        if date_from or date_to:
            date_range: dict = {}
            if date_from:
                date_range["gte"] = date_from.isoformat()
            if date_to:
                date_range["lte"] = date_to.isoformat()
            must.append({"range": {"created_at": date_range}})
        if event_type:
            must.append({"term": {"event_type": event_type}})
        if q:
            must.append({"query_string": {"query": q}})
        body = {
            "query": {"bool": {"must": must}} if must else {"match_all": {}},
            # Mais recente primeiro: sem isto a ordem e a de indexacao, que
            # muda quando o indice e reconstruido.
            "sort": [{"created_at": {"order": "desc", "unmapped_type": "date"}}],
        }
        return get_opensearch_client().search(
            index=_tenant_index_name(tenant_id), body=body, size=limit, from_=offset,
        )

    try:
        result = await asyncio.to_thread(_do_search)
    except NotFoundError:
        # Indice do tenant ainda nao existe -- nenhum evento foi indexado
        # ainda para ele. Nao e erro, e lista vazia.
        return [], 0
    except OpenSearchException as exc:
        raise OpenSearchUnavailableError(str(exc)) from exc

    return result["hits"]["hits"], result["hits"]["total"]["value"]


async def delete_events_older_than(tenant_id: str, cutoff: datetime) -> None:
    def _do_delete():
        get_opensearch_client().delete_by_query(
            index=_tenant_index_name(tenant_id),
            body={"query": {"range": {"created_at": {"lt": cutoff.isoformat()}}}},
        )

    try:
        await asyncio.to_thread(_do_delete)
    except NotFoundError:
        # Indice do tenant ainda nao existe -- nada a apagar.
        pass
    except OpenSearchException:
        # Mesma regra de resiliencia best-effort do restante deste modulo:
        # o Postgres (ja limpo pela Task 20) e a fonte da verdade; o indice
        # so fica temporariamente desatualizado ate o OpenSearch voltar.
        logger.exception("falha ao aplicar retencao no opensearch (tenant=%s)", tenant_id)
