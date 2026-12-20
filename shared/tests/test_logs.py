import json
import logging

from shared.logs import JsonFormatter, request_id_var


def _format(record: logging.LogRecord) -> dict:
    return json.loads(JsonFormatter().format(record))


def test_log_line_is_json_with_request_id_and_extra_fields():
    token = request_id_var.set("req-123")
    try:
        record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        record.status = 200  # what `extra={"status": 200}` does under the hood
        line = _format(record)
    finally:
        request_id_var.reset(token)

    assert line["msg"] == "hello world"
    assert line["level"] == "INFO"
    assert line["request_id"] == "req-123"
    assert line["status"] == 200


def test_request_id_is_omitted_outside_a_request():
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "startup", None, None)
    assert "request_id" not in _format(record)
