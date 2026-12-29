from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_retention_job():
    start_scheduler()
    try:
        job = scheduler.get_job("security_events_retention")
        assert job is not None
    finally:
        scheduler.shutdown(wait=False)
