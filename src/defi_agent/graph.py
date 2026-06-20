"""LangGraph StateGraph wiring with dependency injection.

The router keys off real state fields (``abstained`` / ``approval_required``) —
the artifact's ``risk_tier_high`` was never set by any node. Dependencies (graph
store, rulebook index, Anthropic client, audit log, decision source) are injected
so the eval and tests can substitute offline fakes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from anthropic import AsyncAnthropic
from langgraph.graph import END, START, StateGraph

from defi_agent.audit.log import AuditLog
from defi_agent.chain.graph_store import TxGraphStore
from defi_agent.chain.indexer import Embedder, FakeEmbedder, RulebookIndexer, VoyageEmbedder
from defi_agent.conformal import load_tau
from defi_agent.nodes.abstain import make_abstain_node
from defi_agent.nodes.approval_gate import (
    DecisionSource,
    InProcessDecisionSource,
    make_approval_gate_node,
)
from defi_agent.nodes.close import make_close_node
from defi_agent.nodes.determination import make_determination_node
from defi_agent.nodes.ingest import make_ingest_node
from defi_agent.nodes.screen import screen_node
from defi_agent.nodes.trace import make_trace_node
from defi_agent.state import AddressCase

if TYPE_CHECKING:
    from collections.abc import Callable

    from langgraph.graph.state import CompiledStateGraph

    from defi_agent.config import Settings


@dataclass
class AgentDeps:
    """Everything the graph nodes need, injected for testability."""

    store: TxGraphStore
    indexer: RulebookIndexer
    client: AsyncAnthropic
    audit: AuditLog
    decision_source: DecisionSource
    threshold: float
    trace_depth: int
    model: str
    approval_timeout_s: float
    notifier: Callable[[str, str], None] | None = None


def _route(state: AddressCase) -> str:
    """Abstention routes to human review (via close); a high-risk freeze routes to
    the approval gate; everything else closes directly."""
    if state.get("approval_required") and not state.get("abstained"):
        return "approval_gate"
    return "close"


def _add_node(
    graph: StateGraph[AddressCase, AddressCase, AddressCase, AddressCase],
    name: str,
    fn: object,
) -> None:
    """Add a node. The cast works around LangGraph's contravariant node Protocol,
    which mypy cannot unify from a plain function passed positionally."""
    graph.add_node(name, fn)  # type: ignore[call-overload]


def build_live_deps(
    settings: Settings | None = None,
    *,
    client: AsyncAnthropic | None = None,
    decision_source: DecisionSource | None = None,
    audit: AuditLog | None = None,
) -> AgentDeps:
    """Construct dependencies from settings (loads the graph + builds the index)."""
    from defi_agent.config import get_settings

    cfg = settings or get_settings()
    store = TxGraphStore.load()
    embedder: Embedder = (
        VoyageEmbedder(cfg.voyage_api_key, cfg.voyage_model, cfg.voyage_dim)
        if cfg.voyage_api_key
        else FakeEmbedder(cfg.voyage_dim)
    )
    indexer = RulebookIndexer.in_memory(embedder)
    indexer.build()
    return AgentDeps(
        store=store,
        indexer=indexer,
        client=client or AsyncAnthropic(api_key=cfg.anthropic_api_key or "offline"),
        audit=audit or AuditLog(cfg.audit_log_path),
        decision_source=decision_source or InProcessDecisionSource(),
        threshold=load_tau(cfg.conformal_path),
        trace_depth=cfg.trace_depth,
        model=cfg.sonnet_model,
        approval_timeout_s=float(cfg.approval_timeout_s),
    )


def build_graph(
    deps: AgentDeps | None = None,
) -> CompiledStateGraph[AddressCase, AddressCase, AddressCase, AddressCase]:
    """Wire and compile the screening graph."""
    resolved = deps or build_live_deps()
    graph: StateGraph[AddressCase, AddressCase, AddressCase, AddressCase] = StateGraph(AddressCase)
    _add_node(graph, "ingest", make_ingest_node(resolved.store))
    _add_node(graph, "trace", make_trace_node(resolved.store, resolved.trace_depth))
    _add_node(graph, "screen", screen_node)
    _add_node(
        graph,
        "determination",
        make_determination_node(resolved.client, resolved.indexer, resolved.model),
    )
    _add_node(graph, "abstain", make_abstain_node(resolved.threshold))
    _add_node(
        graph,
        "approval_gate",
        make_approval_gate_node(
            resolved.decision_source, resolved.approval_timeout_s, resolved.notifier
        ),
    )
    _add_node(graph, "close", make_close_node(resolved.audit, resolved.trace_depth))

    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "trace")
    graph.add_edge("trace", "screen")
    graph.add_edge("screen", "determination")
    graph.add_edge("determination", "abstain")
    graph.add_conditional_edges(
        "abstain", _route, {"approval_gate": "approval_gate", "close": "close"}
    )
    graph.add_edge("approval_gate", "close")
    graph.add_edge("close", END)
    return graph.compile()
