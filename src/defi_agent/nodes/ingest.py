"""Ingest node: attach the address's known on-graph label.

Deterministic — parsing an address and looking up its label needs no model, so
ingest stays cheap and fully testable. (The ``haiku_model`` setting is retained
for parity with the documented stack but not invoked here.)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from defi_agent.chain.graph_store import TxGraphStore
    from defi_agent.state import AddressCase


def make_ingest_node(store: TxGraphStore) -> Callable[[AddressCase], dict[str, object]]:
    """Build the ingest node bound to a graph store."""

    def ingest_node(state: AddressCase) -> dict[str, object]:
        return {"node_label": store.node_label(state["address"])}

    return ingest_node
