from datetime import datetime, timedelta, timezone
from app.services.heartbeat_service import is_stale


def test_is_stale_true_after_threshold():
    last = datetime.now(timezone.utc) - timedelta(minutes=10)
    assert is_stale(last, threshold_minutes=5) is True


def test_is_stale_false_within_threshold():
    last = datetime.now(timezone.utc) - timedelta(minutes=1)
    assert is_stale(last, threshold_minutes=5) is False
