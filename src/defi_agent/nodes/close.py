"""Close node: resolve the final recommendation and append to the audit log.

Precedence for the final recommendation:
1. abstained        -> review (routed to a human; never auto-cleared/frozen)
2. human override   -> the human's recommendation
3. approval pending -> review (a freeze that timed out is NOT executed)
4. approval approved-> the determination's recommendation (the freeze stands)
5. otherwise        -> the determination's recommendation
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from defi_agent.audit.log import AuditLog
    from defi_agent.state import AddressCase, Recommendation


def _resolve_final(state: AddressCase) -> tuple[Recommendation, str]:
    determination = state["determination"]
    if state.get("abstained"):
        return "review", "abstain_human_review"

    human = state.get("human_decision")
    status = state.get("approval_status")
    if human is not None and human.action == "override" and human.override_recommendation:
        return human.override_recommendation, "human_override"
    if status == "pending":
        return "review", "approval_pending"
    if status == "approved":
        return determination.recommendation, "approval_approved"
    return determination.recommendation, "auto"


def make_close_node(
    audit: AuditLog, default_trace_depth: int
) -> Callable[[AddressCase], dict[str, object]]:
    """Build the close node bound to an audit log."""

    def close_node(state: AddressCase) -> dict[str, object]:
        determination = state["determination"]
        final, decision = _resolve_final(state)
        trace = state.get("trace")
        depth = trace.max_depth if trace is not None else default_trace_depth
        audit.append(
            case_id=state["case_id"],
            node="close",
            decision=decision,
            rule_ids_cited=[c.rule_id for c in determination.citations],
            confidence=determination.confidence,
            trace_depth=depth,
        )
        return {"final_recommendation": final}

    return close_node
