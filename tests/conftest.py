"""Shared pytest fixtures. Everything here runs with NO live API and NO Qdrant daemon."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests never pick up real credentials from the developer's shell."""
    for key in ("ANTHROPIC_API_KEY", "VOYAGE_API_KEY", "SLACK_BOT_TOKEN"):
        monkeypatch.delenv(key, raising=False)
