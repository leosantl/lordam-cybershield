# backend/app/services/tenant_lookup_service.py
#
# Fase 3: unico ponto de descoberta de tenants ativos, usado pelo job de
# deteccao (app/jobs/detection_job.py) para saber quais tenants avaliar
# ANTES de app.current_tenant_id estar setado -- ver Premissa no cabecalho
# do plano e alembic/versions/0018_tenant_lookup_role.py.
from sqlalchemy import select

from app.database import AsyncSessionTenantLookup
from app.models.tenant import Tenant


async def list_active_tenant_ids() -> list[str]:
    async with AsyncSessionTenantLookup() as session:
        rows = (await session.execute(
            select(Tenant.id).where(Tenant.is_active.is_(True))
        )).scalars().all()
    return [str(r) for r in rows]
