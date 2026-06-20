"""Shared pytest fixtures. Everything here runs with NO live API and NO Qdrant daemon."""

from __future__ import annotations

from collections.abc import Callable, Iterable

import networkx as nx
import pytest

from defi_agent.chain.graph_store import TxGraphStore

StoreFactory = Callable[[Iterable[tuple[str, str, float]], dict[str, str]], TxGraphStore]


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests never pick up real credentials from the developer's shell."""
    for key in ("ANTHROPIC_API_KEY", "VOYAGE_API_KEY", "SLACK_BOT_TOKEN"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def store_factory() -> StoreFactory:
    """Build a small in-memory TxGraphStore from (edges, labels)."""

    def _build(edges: Iterable[tuple[str, str, float]], labels: dict[str, str]) -> TxGraphStore:
        graph: nx.DiGraph = nx.DiGraph()
        for node, label in labels.items():
            graph.add_node(node, label=label)
        for src, dst, value in edges:
            graph.add_edge(src, dst, value=value)
        return TxGraphStore(graph)

    return _build
