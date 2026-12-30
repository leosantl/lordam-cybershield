import asyncio

from app.jobs.scheduler import scheduler, start_scheduler


def test_start_scheduler_registers_detection_job():
    # AsyncIOScheduler.start()/.shutdown() bind to whatever asyncio.get_event_loop()
    # reports as "current" for this thread. A pytest-asyncio test elsewhere in the
    # suite (function-scoped event_loop fixture) can leave a *closed* loop marked
    # current, which this sync test would otherwise inherit regardless of file
    # order. Bind our own fresh loop so this test's outcome never depends on what
    # ran before it.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        start_scheduler()
        job = scheduler.get_job("detection_rules_evaluation")
        assert job is not None
    finally:
        # AsyncIOScheduler.shutdown() is itself dispatched via
        # call_soon_threadsafe onto the bound loop (see
        # apscheduler.schedulers.asyncio.run_in_event_loop) -- it only takes
        # effect once that loop actually runs a turn, which a plain sync test
        # never does on its own. Pump the loop once so the real shutdown body
        # (state -> STOPPED) executes before we close it, and reset
        # _eventloop so the next test's start() rebinds to its own loop
        # instead of reusing this (closed) one -- AsyncIOScheduler.start()
        # only assigns _eventloop when it is still falsy.
        scheduler.shutdown(wait=False)
        loop.run_until_complete(asyncio.sleep(0))
        scheduler._eventloop = None
        asyncio.set_event_loop(None)
        loop.close()
