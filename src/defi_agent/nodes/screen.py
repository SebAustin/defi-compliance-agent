"""Screen node: map the completed trace to the list of rules that fired."""

from __future__ import annotations

from typing import TYPE_CHECKING

from defi_agent.chain.typology import screen_trace

if TYPE_CHECKING:
    from defi_agent.state import AddressCase, FiredHeuristic


def screen_node(state: AddressCase) -> dict[str, list[FiredHeuristic]]:
    """Run the heuristics mapping over the trace to produce fired rules."""
    trace = state["trace"]
    return {"fired_rules": screen_trace(trace)}
