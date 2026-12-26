# backend/app/jobs/cert_check_job.py
from typing import Callable, Awaitable

async def run_cert_check_for_all_tenants(certs: list[dict], checker: Callable[..., Awaitable]) -> None:
    for cert in certs:
        await checker(tenant_id=cert["tenant_id"], actor_user_id=cert["actor_user_id"],
                       common_name=cert["common_name"], not_valid_after=cert["not_valid_after"])
