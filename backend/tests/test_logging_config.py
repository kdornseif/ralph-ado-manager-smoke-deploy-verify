"""Tests for structured JSON logging and error response handlers."""

import json
import logging

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from ralph_ado.logging_config import JsonFormatter, configure_logging
from ralph_ado.main import app

# ---------------------------------------------------------------------------
# JsonFormatter unit tests
# ---------------------------------------------------------------------------


def _make_record(msg="hello", level=logging.INFO, name="test.logger", **extra_fields):
    record = logging.LogRecord(
        name=name,
        level=level,
        pathname=__file__,
        lineno=1,
        msg=msg,
        args=(),
        exc_info=None,
    )
    for key, value in extra_fields.items():
        setattr(record, key, value)
    return record


def test_json_formatter_required_keys():
    """Every log record must produce JSON with the four required keys."""
    fmt = JsonFormatter()
    output = fmt.format(_make_record("test message"))
    data = json.loads(output)
    assert "timestamp" in data
    assert "level" in data
    assert "logger" in data
    assert "message" in data
    assert data["message"] == "test message"
    assert data["level"] == "INFO"
    assert data["logger"] == "test.logger"


def test_json_formatter_timestamp_iso8601():
    """Timestamp must be a valid ISO 8601 string with a UTC timezone."""
    from datetime import datetime

    fmt = JsonFormatter()
    output = fmt.format(_make_record("ts test"))
    data = json.loads(output)
    ts = data["timestamp"]
    parsed = datetime.fromisoformat(ts)
    assert parsed.tzinfo is not None


def test_json_formatter_extra_fields_captured():
    """Extra fields attached to the record appear under the 'extra' key."""
    fmt = JsonFormatter()
    record = _make_record("req", method="GET", path="/health", status_code=200)
    output = fmt.format(record)
    data = json.loads(output)
    assert "extra" in data
    assert data["extra"]["method"] == "GET"
    assert data["extra"]["path"] == "/health"
    assert data["extra"]["status_code"] == 200


def test_json_formatter_no_extra_omits_key():
    """When no extra fields are attached, the 'extra' key must be absent."""
    fmt = JsonFormatter()
    output = fmt.format(_make_record("plain"))
    data = json.loads(output)
    assert "extra" not in data


def test_json_formatter_exception_included():
    """Exception info must be serialized and included in 'exception'."""
    import sys

    fmt = JsonFormatter()
    try:
        raise ValueError("boom")
    except ValueError:
        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="exc.logger",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="error occurred",
        args=(),
        exc_info=exc_info,
    )
    output = fmt.format(record)
    data = json.loads(output)
    assert "exception" in data
    assert "ValueError" in data["exception"]
    assert "boom" in data["exception"]


def test_configure_logging_sets_json_handler():
    """After configure_logging(), the root logger has at least one JsonFormatter handler."""
    configure_logging("DEBUG")
    root = logging.getLogger()
    json_handlers = [h for h in root.handlers if isinstance(h.formatter, JsonFormatter)]
    assert len(json_handlers) >= 1
    assert root.level == logging.DEBUG


# ---------------------------------------------------------------------------
# HTTP exception handler tests (using a minimal isolated FastAPI app)
# ---------------------------------------------------------------------------


def _make_test_app() -> FastAPI:
    """Return a minimal FastAPI app that shares the same exception handlers as main."""
    from ralph_ado.main import http_exception_handler, unhandled_exception_handler

    mini = FastAPI()
    mini.add_exception_handler(HTTPException, http_exception_handler)
    mini.add_exception_handler(Exception, unhandled_exception_handler)

    @mini.get("/raises-404")
    async def _raise_404():
        raise HTTPException(status_code=404, detail="not found")

    @mini.get("/raises-500")
    async def _raise_500():
        raise RuntimeError("unexpected failure")

    return mini


@pytest.mark.asyncio
async def test_http_exception_includes_status_code():
    """HTTPException responses must include both 'detail' and 'status_code' in JSON body."""
    mini = _make_test_app()
    async with AsyncClient(transport=ASGITransport(app=mini), base_url="http://test") as ac:
        response = await ac.get("/raises-404")

    assert response.status_code == 404
    body = response.json()
    assert body["status_code"] == 404
    assert body["detail"] == "not found"
    assert response.headers["content-type"].startswith("application/json")


@pytest.mark.asyncio
async def test_unhandled_exception_handler_function_returns_json_500():
    """The unhandled_exception_handler function must return a 500 JSON response payload."""
    from unittest.mock import MagicMock

    from ralph_ado.main import unhandled_exception_handler

    request = MagicMock()
    request.method = "GET"
    request.url.path = "/test-path"

    response = await unhandled_exception_handler(request, RuntimeError("boom"))
    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["status_code"] == 500
    assert body["detail"] == "Internal server error"


# ---------------------------------------------------------------------------
# Request logging middleware test (via the main app)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_request_logging_middleware_logs_request():
    """The middleware must emit a structured log record with method, path, and status_code."""
    # Use a custom in-memory handler to avoid conflicts with configure_logging() handlers.
    captured: list[logging.LogRecord] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record)

    handler = _Capture()
    main_logger = logging.getLogger("ralph_ado.main")
    main_logger.addHandler(handler)
    main_logger.setLevel(logging.INFO)
    original_propagate = main_logger.propagate
    main_logger.propagate = False

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            await ac.get("/health")
    finally:
        main_logger.removeHandler(handler)
        main_logger.propagate = original_propagate

    assert captured, "No log records emitted by RequestLoggingMiddleware"
    record = captured[0]
    assert hasattr(record, "method"), "Missing 'method' extra field"
    assert hasattr(record, "path"), "Missing 'path' extra field"
    assert hasattr(record, "status_code"), "Missing 'status_code' extra field"
    assert record.method == "GET"
    assert record.path == "/health"
    assert record.status_code == 200
    assert hasattr(record, "duration_ms"), "Missing 'duration_ms' extra field"


@pytest.mark.asyncio
async def test_middleware_returns_json_500_on_unhandled_exception():
    """The request logging middleware must return a JSON 500 when a route raises an exception."""
    # Add a temporary route that raises a bare RuntimeError
    async def _raise_runtime(request: Request):  # noqa: ARG001
        raise RuntimeError("middleware-caught error")

    route = APIRoute("/test-mw-500", _raise_runtime, methods=["GET"])
    app.routes.append(route)

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/test-mw-500")
    finally:
        app.routes.remove(route)

    assert response.status_code == 500
    body = response.json()
    assert body["status_code"] == 500
    assert body["detail"] == "Internal server error"
    assert response.headers["content-type"].startswith("application/json")
