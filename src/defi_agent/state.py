"""Graph state and the pydantic models that flow through it.

``AddressCase`` is the single source of truth for the LangGraph state shape. The
pydantic models (``TraceResult``, ``RiskDetermination`` …) are stored as objects
inside the state: LangGraph's serializer handles pydantic models, and the MVP
runs without a persistent checkpointer, so direct objects are both ergonomic and
safe. Every node receives and returns ``AddressCase``.
"""

from __future__ import annotations

from typing import Literal, NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict, Field

RiskTier = Literal["low", "medium", "high"]
Recommendation = Literal["clear", "review", "freeze"]
ApprovalStatus = Literal["not_required", "pending", "approved", "overridden"]
HumanAction = Literal["approve", "override", "request_info"]
NodeName = Literal[
    "ingest", "trace", "screen", "determination", "abstain", "approval_gate", "close"
]


class FiredRule(BaseModel):
    """A single citation: which rule fired and the exact clause text cited."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str
    cited_text: str
    start_char: int
    end_char: int


class FiredHeuristic(BaseModel):
    """A heuristic that fired during screening, mapped to a rulebook rule_id."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str
    category: str
    detail: str
    hop_distance: int | None = None


class TraceResult(BaseModel):
    """Outcome of the multi-hop fund-flow trace over the transaction graph."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_depth: int
    sanctioned_exposure: bool
    sanctioned_hop: int | None
    mixer_exposure: bool
    mixer_hop: int | None
    exposure_path: list[str]
    peel_chain_detected: bool
    rapid_passthrough_detected: bool


class RiskDetermination(BaseModel):
    """The cited risk determination produced by the determination node."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_tier: RiskTier
    recommendation: Recommendation
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[FiredRule]


class HumanDecision(BaseModel):
    """A human approver's decision at the approval gate."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: HumanAction
    actor: str
    override_recommendation: Recommendation | None = None
    note: str = ""


class AddressCase(TypedDict):
    """LangGraph state for one screened address — the single source of truth."""

    case_id: str
    address: str
    tx_context: str
    node_label: NotRequired[str]
    trace: NotRequired[TraceResult]
    fired_rules: NotRequired[list[FiredHeuristic]]
    determination: NotRequired[RiskDetermination]
    abstained: NotRequired[bool]
    approval_required: NotRequired[bool]
    approval_status: NotRequired[ApprovalStatus]
    human_decision: NotRequired[HumanDecision]
    final_recommendation: NotRequired[Recommendation]
