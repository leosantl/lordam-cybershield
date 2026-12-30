# Fecha a lacuna encontrada no design desta fase: retention_policies
# existia so como model desde a Fase 1, sem nenhum mecanismo que de fato
# apagasse dados vencidos (mesmo padrao de "tabela orfa" ja visto com
# ApiKey antes da issue #4).
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import AsyncSessionLocal
from app.jobs.detection_job import run_detection_for_all_tenants
from app.jobs.notification_dispatch_job import run_notification_dispatch_for_all_tenants
from app.jobs.retention_job import run_retention_for_all_tenants

scheduler = AsyncIOScheduler()


async def _run_retention_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_retention_for_all_tenants(session)


async def _run_detection_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_detection_for_all_tenants(session)


async def _run_notification_dispatch_job() -> None:
    async with AsyncSessionLocal() as session:
        await run_notification_dispatch_for_all_tenants(session)


def start_scheduler() -> None:
    if not scheduler.get_job("security_events_retention"):
        scheduler.add_job(_run_retention_job, "cron", hour=4, id="security_events_retention")
    if not scheduler.get_job("detection_rules_evaluation"):
        scheduler.add_job(_run_detection_job, "interval", minutes=1, id="detection_rules_evaluation")
    if not scheduler.get_job("notification_dispatch"):
        scheduler.add_job(_run_notification_dispatch_job, "interval", minutes=2, id="notification_dispatch")
    if not scheduler.running:
        scheduler.start()
