"""Approval gate: human-in-the-loop for high-risk freezes.

A high-risk freeze never auto-executes. The node waits for a human decision from
an injected ``DecisionSource`` (resolved by a Slack callback or the
``POST /approvals/{id}`` endpoint). On timeout it stays PENDING — the system fails
safe toward human review, never toward an automated freeze.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol

from defi_agent.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from defi_agent.state import AddressCase, ApprovalStatus, HumanDecision

log = get_logger(__name__)


class DecisionSource(Protocol):
    """Source of human approval decisions, keyed by approval id."""

    async def await_decision(self, approval_id: str, timeout_s: float) -> HumanDecision | None: ...


class InProcessDecisionSource:
    """Single-process decision registry backed by asyncio events.

    Multi-replica deployments would back this with Redis pub/sub; out of MVP scope.
    """

    def __init__(self) -> None:
        self._events: dict[str, asyncio.Event] = {}
        self._decisions: dict[str, HumanDecision] = {}

    def _event(self, approval_id: str) -> asyncio.Event:
        return self._events.setdefault(approval_id, asyncio.Event())

    def register(self, approval_id: str) -> None:
        self._event(approval_id)

    def resolve(self, approval_id: str, decision: HumanDecision) -> None:
        """Record a human decision and wake any waiter."""
        self._decisions[approval_id] = decision
        self._event(approval_id).set()

    def pending(self) -> list[str]:
        """Approval ids still awaiting a decision."""
        return [aid for aid, ev in self._events.items() if not ev.is_set()]

    async def await_decision(self, approval_id: str, timeout_s: float) -> HumanDecision | None:
        event = self._event(approval_id)
        try:
            await asyncio.wait_for(event.wait(), timeout_s)
        except TimeoutError:
            return None
        return self._decisions.get(approval_id)


def make_approval_gate_node(
    source: DecisionSource,
    timeout_s: float,
    notifier: Callable[[str, str], None] | None = None,
) -> Callable[[AddressCase], Awaitable[dict[str, object]]]:
    """Build the approval-gate node bound to a decision source."""

    async def approval_gate_node(state: AddressCase) -> dict[str, object]:
        approval_id = state["case_id"]
        if notifier is not None:
            determination = state["determination"]
            notifier(
                approval_id,
                f"High-risk freeze pending approval for {state['address']} "
                f"(confidence {determination.confidence:.2f}).",
            )
        decision = await source.await_decision(approval_id, timeout_s)
        if decision is None:
            log.info("approval_timeout_pending", approval_id=approval_id)
            return {"approval_status": "pending"}
        status: ApprovalStatus = (
            "approved"
            if decision.action == "approve"
            else "overridden"
            if decision.action == "override"
            else "pending"
        )
        return {"approval_status": status, "human_decision": decision}

    return approval_gate_node
