import asyncio

from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_notification_dispatch_job():
    # See the matching comment in test_detection_scheduler.py: bind our own
    # fresh event loop so this test never inherits a closed "current" loop
    # left behind by an unrelated pytest-asyncio test earlier in the suite.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        start_scheduler()
        job = scheduler.get_job("notification_dispatch")
        assert job is not None
    finally:
        # See the matching comment in test_detection_scheduler.py.
        scheduler.shutdown(wait=False)
        loop.run_until_complete(asyncio.sleep(0))
        scheduler._eventloop = None
        asyncio.set_event_loop(None)
        loop.close()
