"""Typed errors. Contracts fail loudly — never a silent default."""

from __future__ import annotations


class DefiAgentError(Exception):
    """Base class for all defi-agent errors."""


class CitationContractError(DefiAgentError):
    """A review/freeze determination was produced with no cited rule basis.

    An exchange cannot freeze funds on an uncited determination, so this is a
    hard failure rather than a degraded result.
    """


class DeterminationParseError(DefiAgentError):
    """The model response could not be parsed into a RiskDetermination.

    Raised instead of defaulting to ``clear`` — a parse failure must never become
    a hidden false negative.
    """


class ConfigError(DefiAgentError):
    """Required configuration (e.g. an API key on the live path) is missing."""


class GraphDataError(DefiAgentError):
    """The synthetic transaction graph is missing or inconsistent."""
