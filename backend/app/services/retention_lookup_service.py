# backend/app/services/retention_lookup_service.py
#
# Fix pos-Fase-2: unico ponto de descoberta de politicas de retencao, usado
# por run_retention_for_all_tenants (app/jobs/retention_job.py) para saber
# quais tenants/politicas existem ANTES de app.current_tenant_id estar
# setado -- ver alembic/versions/0016_retention_lookup_role.py.
from sqlalchemy import select

from app.database import AsyncSessionRetentionLookup
from app.models.retention import RetentionPolicy


async def list_retention_policies(resource_types: set[str]) -> list[tuple[str, str, int]]:
    async with AsyncSessionRetentionLookup() as session:
        rows = (await session.execute(
            select(RetentionPolicy.tenant_id, RetentionPolicy.resource_type, RetentionPolicy.retention_days)
            .where(RetentionPolicy.resource_type.in_(resource_types))
        )).all()
    return [(str(r[0]), r[1], r[2]) for r in rows]
