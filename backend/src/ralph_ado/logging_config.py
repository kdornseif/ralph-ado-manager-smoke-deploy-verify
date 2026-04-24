"""Structured JSON logging configuration for the ADO Manager backend."""

import json
import logging
import sys
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON for machine consumption."""

    def format(self, record: logging.LogRecord) -> str:
        # Base structured payload
        payload: dict = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include exception traceback when present
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        # Collect any extra fields attached at the call site (skip stdlib internals)
        _stdlib_keys = {
            "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
            "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread", "threadName",
            "processName", "process", "message", "taskName",
        }
        extra = {k: v for k, v in record.__dict__.items() if k not in _stdlib_keys}
        if extra:
            payload["extra"] = extra

        return json.dumps(payload, default=str)


def configure_logging(log_level: str = "INFO") -> None:
    """Configure the root logger and uvicorn loggers to emit structured JSON.

    Call this once at application startup before any other logging occurs.
    All output goes to stdout so container runtimes can capture it.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    level = getattr(logging, log_level.upper(), logging.INFO)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    # Replace uvicorn loggers so their output is JSON as well
    for uvicorn_logger_name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(uvicorn_logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.addHandler(handler)
        uvicorn_logger.setLevel(level)
        uvicorn_logger.propagate = False
