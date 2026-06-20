"""Scaffold smoke test: the package imports and the state contracts hold."""

from __future__ import annotations

import defi_agent
from defi_agent.config import get_settings
from defi_agent.exceptions import CitationContractError, DefiAgentError
from defi_agent.state import RiskDetermination


def test_version_present() -> None:
    assert defi_agent.__version__ == "0.1.0"


def test_settings_load_without_secrets() -> None:
    settings = get_settings()
    assert settings.trace_depth == 3
    assert settings.abstention_alpha == 0.05
    assert settings.anthropic_api_key == ""


def test_citation_error_is_defi_error() -> None:
    assert issubclass(CitationContractError, DefiAgentError)


def test_determination_confidence_is_bounded() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RiskDetermination(
            risk_tier="low",
            recommendation="clear",
            rationale="x",
            confidence=1.5,
            citations=[],
        )
