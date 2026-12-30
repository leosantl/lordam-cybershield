from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_detection_job():
    start_scheduler()
    try:
        job = scheduler.get_job("detection_rules_evaluation")
        assert job is not None
    finally:
        scheduler.shutdown(wait=False)
