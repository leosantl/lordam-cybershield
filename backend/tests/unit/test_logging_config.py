import json
import logging

from app.logging_config import configure_logging

def test_log_record_is_json(capsys):
    configure_logging()
    logger = logging.getLogger("lordam.test")
    logger.info("hello", extra={"request_id": "abc"})
    captured = capsys.readouterr()
    record = json.loads(captured.err.strip().splitlines()[-1])
    assert record["message"] == "hello"
    assert record["request_id"] == "abc"
