"""Structured logging (structlog). ``print()`` is forbidden in ``src/``."""

from __future__ import annotations

import logging
import sys

import structlog

_configured = False


def configure_logging(*, json_logs: bool = False, level: int = logging.INFO) -> None:
    """Configure process-wide structlog rendering. Idempotent."""
    global _configured  # noqa: PLW0603
    if _configured:
        return

    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if json_logs else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(name: str | None = None, **initial: object) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger, configuring defaults on first use."""
    if not _configured:
        configure_logging()
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name, **initial)
    return logger
