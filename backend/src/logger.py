"""
Structured Logging: Configures Python logging with JSON output for the API.

ETL pipelines continue to use tqdm for progress bars.
API requests use structured JSON logging with request metadata.
"""

import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar

# Context variable for request-scoped metadata
_request_id: ContextVar[str] = ContextVar("request_id", default="")


class JSONFormatter(logging.Formatter):
    """Format log records as JSON for structured log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add request ID if available
        req_id = _request_id.get("")
        if req_id:
            log_entry["request_id"] = req_id

        # Add extra fields from record
        for key in ("query_hash", "model", "latency_ms", "retrieval_count",
                     "status_code", "method", "path"):
            val = getattr(record, key, None)
            if val is not None:
                log_entry[key] = val

        # Add exception info if present
        if record.exc_info and record.exc_info[0]:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


def setup_logging(level: str = "INFO") -> None:
    """Configure structured JSON logging for the application.
    
    Call this once at application startup (e.g., in api.py lifespan).
    """
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Remove existing handlers
    for handler in root.handlers[:]:
        root.removeHandler(handler)

    # JSON handler for structured output
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    root.addHandler(handler)

    # Suppress noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def generate_request_id() -> str:
    """Generate a short unique request ID."""
    return uuid.uuid4().hex[:8]


def set_request_id(req_id: str) -> None:
    """Set the request ID for the current async context."""
    _request_id.set(req_id)


def get_request_id() -> str:
    """Get the request ID for the current async context."""
    return _request_id.get("")
