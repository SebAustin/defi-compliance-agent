"""Transaction-graph store: a thin, typed wrapper over a ``networkx`` DiGraph.

An edge ``src -> dst`` means value flowed from ``src`` to ``dst``. Compliance
tracing follows *provenance* — the reverse direction (incoming edges) — to answer
"where did this address's funds come from". ``trace_exposure`` is a reverse BFS
that finds the nearest sanctioned and mixer entities within ``max_depth`` hops.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx

from defi_agent.exceptions import GraphDataError

#: Canonical, deterministic graph file (node-link JSON). Committed to the repo.
GRAPH_JSON_PATH = Path(__file__).resolve().parents[1] / "data" / "tx_graph.json"

LABEL_SANCTIONED = "sanctioned"
LABEL_MIXER = "mixer"
LABEL_EXCHANGE = "exchange"
LABEL_UNKNOWN = "unknown"


@dataclass(frozen=True)
class ExposureScan:
    """Label-based exposure found by the reverse BFS (no value heuristics here)."""

    sanctioned_hop: int | None
    mixer_hop: int | None
    exposure_path: list[str] = field(default_factory=list)


class TxGraphStore:
    """Load and query the synthetic transaction graph."""

    def __init__(self, graph: nx.DiGraph) -> None:
        self._g = graph

    # -- construction -------------------------------------------------------
    @classmethod
    def load(cls, path: Path | str = GRAPH_JSON_PATH) -> TxGraphStore:
        """Load the graph from canonical node-link JSON."""
        p = Path(path)
        if not p.exists():
            msg = f"transaction graph not found at {p} — run `make gen-data` first"
            raise GraphDataError(msg)
        data = json.loads(p.read_text())
        graph: nx.DiGraph = nx.node_link_graph(data, directed=True, multigraph=False, edges="edges")
        return cls(graph)

    # -- basic accessors ----------------------------------------------------
    @property
    def graph(self) -> nx.DiGraph:
        return self._g

    def has_node(self, addr: str) -> bool:
        return bool(self._g.has_node(addr))

    def node_label(self, addr: str) -> str:
        """Return the address's label, or ``unknown`` if absent/unlabelled."""
        if not self._g.has_node(addr):
            return LABEL_UNKNOWN
        label = self._g.nodes[addr].get("label", LABEL_UNKNOWN)
        return str(label)

    def neighbors_out(self, addr: str) -> list[str]:
        """Addresses this address sent funds to (successors)."""
        if not self._g.has_node(addr):
            return []
        return list(self._g.successors(addr))

    def neighbors_in(self, addr: str) -> list[str]:
        """Addresses that sent funds to this address (predecessors)."""
        if not self._g.has_node(addr):
            return []
        return list(self._g.predecessors(addr))

    def in_edges_values(self, addr: str) -> list[tuple[str, float]]:
        """(predecessor, value) for every inbound edge."""
        if not self._g.has_node(addr):
            return []
        return [(u, float(d.get("value", 0.0))) for u, _, d in self._g.in_edges(addr, data=True)]

    def out_edges_values(self, addr: str) -> list[tuple[str, float]]:
        """(successor, value) for every outbound edge."""
        if not self._g.has_node(addr):
            return []
        return [(v, float(d.get("value", 0.0))) for _, v, d in self._g.out_edges(addr, data=True)]

    # -- tracing ------------------------------------------------------------
    def trace_exposure(self, addr: str, max_depth: int) -> ExposureScan:
        """Reverse-BFS provenance trace: nearest sanctioned/mixer within depth.

        Returns the hop distance to the nearest sanctioned and mixer entities and
        the address path from ``addr`` to the nearest flagged entity (sanctioned
        preferred over mixer when both exist).
        """
        sanctioned_hop: int | None = None
        mixer_hop: int | None = None
        sanctioned_path: list[str] = []
        mixer_path: list[str] = []

        if not self._g.has_node(addr):
            return ExposureScan(None, None, [])

        parent: dict[str, str] = {}
        visited: set[str] = {addr}
        frontier: deque[tuple[str, int]] = deque([(addr, 0)])

        while frontier:
            node, depth = frontier.popleft()
            if depth >= max_depth:
                continue
            for pred in self._g.predecessors(node):
                if pred in visited:
                    continue
                visited.add(pred)
                parent[pred] = node
                hop = depth + 1
                label = self.node_label(pred)
                if label == LABEL_SANCTIONED and sanctioned_hop is None:
                    sanctioned_hop = hop
                    sanctioned_path = self._path_to(addr, pred, parent)
                elif label == LABEL_MIXER and mixer_hop is None:
                    mixer_hop = hop
                    mixer_path = self._path_to(addr, pred, parent)
                frontier.append((pred, hop))

        exposure_path = sanctioned_path or mixer_path
        return ExposureScan(sanctioned_hop, mixer_hop, exposure_path)

    @staticmethod
    def _path_to(start: str, target: str, parent: dict[str, str]) -> list[str]:
        """Reconstruct the address path start -> ... -> target via parent links."""
        path = [target]
        node = target
        while node != start:
            node = parent[node]
            path.append(node)
        path.reverse()
        return path
