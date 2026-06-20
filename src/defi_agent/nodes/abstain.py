"""Abstain node: conformal abstention to human review.

Nonconformity is ``1 - confidence``. When it exceeds the calibrated threshold tau
the case is abstained and routed to a human. ``approval_required`` marks the
high-risk freeze path for the Slack approval gate (the router prioritises
abstention over the gate).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from defi_agent.state import AddressCase


def make_abstain_node(threshold: float) -> Callable[[AddressCase], dict[str, object]]:
    """Build the abstain node bound to a calibrated threshold tau."""

    def abstain_node(state: AddressCase) -> dict[str, object]:
        determination = state["determination"]
        nonconformity = 1.0 - determination.confidence
        abstained = nonconformity > threshold
        approval_required = (
            determination.risk_tier == "high" and determination.recommendation == "freeze"
        )
        return {"abstained": abstained, "approval_required": approval_required}

    return abstain_node
