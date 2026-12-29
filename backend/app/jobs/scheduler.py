# Fecha a lacuna encontrada no design desta fase: retention_policies
# existia so como model desde a Fase 1, sem nenhum mecanismo que de fato
# apagasse dados vencidos (mesmo padrao de "tabela orfa" ja visto com
# ApiKey antes da issue #4).
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import AsyncSessionLocal
from app.jobs.retention_job import run_retention_for_all_tenants

scheduler = AsyncIOScheduler()


async def _run_retention_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_retention_for_all_tenants(session)


def start_scheduler() -> None:
    if not scheduler.get_job("security_events_retention"):
        scheduler.add_job(_run_retention_job, "cron", hour=4, id="security_events_retention")
    if not scheduler.running:
        scheduler.start()
