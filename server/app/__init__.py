"""Placement Readiness Platform — server application package.

Logging is configured here so it takes effect as soon as any ``app.*`` module
is first imported, regardless of which entry-point (uvicorn, pytest, etc.) is
used.
"""

from app.logging_config import configure_logging

configure_logging()
