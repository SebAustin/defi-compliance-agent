"""Approval gate: never auto-freeze. Timeout stays pending; approve/override honored."""

from __future__ import annotations

import pytest

from defi_agent.nodes.approval_gate import InProcessDecisionSource, make_approval_gate_node
from defi_agent.state import FiredRule, HumanDecision, RiskDetermination

_DET = RiskDetermination(
    risk_tier="high",
    recommendation="freeze",
    rationale="direct sanctioned exposure",
    confidence=0.92,
    citations=[FiredRule(rule_id="CHAIN-001", cited_text="c", start_char=0, end_char=1)],
)
_STATE = {"case_id": "c1", "address": "0xSYNTH_A", "tx_context": "x", "determination": _DET}


@pytest.mark.asyncio
async def test_timeout_stays_pending_never_freezes() -> None:
    source = InProcessDecisionSource()
    node = make_approval_gate_node(source, timeout_s=0.01)
    out = await node(_STATE)
    assert out["approval_status"] == "pending"
    assert "human_decision" not in out


@pytest.mark.asyncio
async def test_approval_marks_approved() -> None:
    source = InProcessDecisionSource()
    source.resolve("c1", HumanDecision(action="approve", actor="officer"))
    node = make_approval_gate_node(source, timeout_s=1.0)
    out = await node(_STATE)
    assert out["approval_status"] == "approved"


@pytest.mark.asyncio
async def test_override_is_honored() -> None:
    source = InProcessDecisionSource()
    source.resolve(
        "c1",
        HumanDecision(action="override", actor="officer", override_recommendation="clear"),
    )
    node = make_approval_gate_node(source, timeout_s=1.0)
    out = await node(_STATE)
    assert out["approval_status"] == "overridden"
    decision = out["human_decision"]
    assert isinstance(decision, HumanDecision)
    assert decision.override_recommendation == "clear"


@pytest.mark.asyncio
async def test_notifier_is_invoked() -> None:
    source = InProcessDecisionSource()
    source.resolve("c1", HumanDecision(action="approve", actor="officer"))
    seen: list[tuple[str, str]] = []
    node = make_approval_gate_node(
        source, timeout_s=1.0, notifier=lambda aid, msg: seen.append((aid, msg))
    )
    await node(_STATE)
    assert seen
    assert seen[0][0] == "c1"


def test_pending_lists_unresolved() -> None:
    source = InProcessDecisionSource()
    source.register("c1")
    source.resolve("c2", HumanDecision(action="approve", actor="o"))
    assert source.pending() == ["c1"]
