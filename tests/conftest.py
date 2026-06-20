"""Shared pytest fixtures. Everything here runs with NO live API and NO Qdrant daemon."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from types import SimpleNamespace
from typing import Any

import networkx as nx
import pytest
from anthropic.types import CitationCharLocation, TextBlock

from defi_agent.chain.graph_store import TxGraphStore
from defi_agent.chain.indexer import FakeEmbedder, RulebookIndexer

StoreFactory = Callable[[Iterable[tuple[str, str, float]], dict[str, str]], TxGraphStore]
FakeAnthropicFactory = Callable[..., "FakeAnthropic"]


class _FakeMessages:
    """Stand-in for ``client.messages`` that records calls and returns a canned reply."""

    def __init__(self, response: object) -> None:
        self._response = response
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> object:
        self.calls.append(kwargs)
        return self._response


class FakeAnthropic:
    """Offline stand-in for ``anthropic.AsyncAnthropic`` (duck-typed)."""

    def __init__(self, response: object) -> None:
        self.messages = _FakeMessages(response)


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


@pytest.fixture
def fake_anthropic_factory() -> FakeAnthropicFactory:
    """Build a FakeAnthropic returning a reply with given text + char-location citations."""

    def _make(text: str, citation_specs: Sequence[tuple[str, str]] = ()) -> FakeAnthropic:
        citations = [
            CitationCharLocation(
                type="char_location",
                cited_text=cited,
                document_index=i,
                document_title=rule_id,
                start_char_index=0,
                end_char_index=len(cited),
            )
            for i, (rule_id, cited) in enumerate(citation_specs)
        ]
        block = TextBlock(type="text", text=text, citations=list(citations) or None)
        return FakeAnthropic(SimpleNamespace(content=[block]))

    return _make


@pytest.fixture
def rulebook_indexer() -> RulebookIndexer:
    """An in-memory rulebook index built with the offline FakeEmbedder."""
    indexer = RulebookIndexer.in_memory(FakeEmbedder(64))
    indexer.build()
    return indexer


@pytest.fixture
def eval_cases() -> list[dict[str, Any]]:
    """The committed labeled eval cases."""
    import json
    from pathlib import Path

    lines = Path("evals/cases.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


@pytest.fixture
def build_deps() -> Callable[..., Any]:
    """Build AgentDeps over the committed graph with an injected fake client."""

    def _make(
        *,
        client: object,
        audit_path: object,
        decision_source: object | None = None,
        timeout: float = 0.05,
        threshold: float = 0.5,
    ) -> Any:
        from defi_agent.audit.log import AuditLog
        from defi_agent.chain.graph_store import TxGraphStore
        from defi_agent.graph import AgentDeps
        from defi_agent.nodes.approval_gate import InProcessDecisionSource

        indexer = RulebookIndexer.in_memory(FakeEmbedder(64))
        indexer.build()
        return AgentDeps(
            store=TxGraphStore.load(),
            indexer=indexer,
            client=client,  # type: ignore[arg-type]
            audit=AuditLog(audit_path),  # type: ignore[arg-type]
            decision_source=decision_source or InProcessDecisionSource(),  # type: ignore[arg-type]
            threshold=threshold,
            trace_depth=3,
            model="claude-sonnet-4-6",
            approval_timeout_s=timeout,
        )

    return _make
