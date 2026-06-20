"""Trace node: multi-hop fund-flow trace assembled into a TraceResult."""

from __future__ import annotations

from typing import TYPE_CHECKING

from defi_agent.chain.heuristics import peel_chain, rapid_passthrough
from defi_agent.state import AddressCase, TraceResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from defi_agent.chain.graph_store import TxGraphStore


def make_trace_node(
    store: TxGraphStore, trace_depth: int
) -> Callable[[AddressCase], dict[str, TraceResult]]:
    """Build the trace node bound to a graph store and trace depth."""

    def trace_node(state: AddressCase) -> dict[str, TraceResult]:
        addr = state["address"]
        scan = store.trace_exposure(addr, trace_depth)
        trace = TraceResult(
            max_depth=trace_depth,
            sanctioned_exposure=scan.sanctioned_hop is not None,
            sanctioned_hop=scan.sanctioned_hop,
            mixer_exposure=scan.mixer_hop is not None,
            mixer_hop=scan.mixer_hop,
            exposure_path=scan.exposure_path,
            peel_chain_detected=peel_chain(store, addr),
            rapid_passthrough_detected=rapid_passthrough(store, addr),
        )
        return {"trace": trace}

    return trace_node
