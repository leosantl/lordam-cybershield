import asyncio
from unittest.mock import AsyncMock
from app.jobs.cert_check_job import run_cert_check_for_all_tenants

def test_cert_check_job_calls_checker_per_tenant():
    checker = AsyncMock()
    certs = [{"tenant_id": "t1", "common_name": "a", "not_valid_after": None, "actor_user_id": "sys"}]
    asyncio.run(run_cert_check_for_all_tenants(certs, checker=checker))
    checker.assert_awaited_once()
