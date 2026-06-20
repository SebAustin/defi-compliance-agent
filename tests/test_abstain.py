"""Abstain node: low confidence abstains; high-risk freeze flags approval."""

from __future__ import annotations

from defi_agent.nodes.abstain import make_abstain_node
from defi_agent.state import FiredRule, RiskDetermination


def _determination(tier: str, recommendation: str, confidence: float) -> RiskDetermination:
    return RiskDetermination(
        risk_tier=tier,  # type: ignore[arg-type]
        recommendation=recommendation,  # type: ignore[arg-type]
        rationale="x",
        confidence=confidence,
        citations=[FiredRule(rule_id="CHAIN-001", cited_text="c", start_char=0, end_char=1)],
    )


def test_low_confidence_abstains() -> None:
    node = make_abstain_node(0.3)
    out = node({"determination": _determination("high", "freeze", 0.5)})  # nonconformity 0.5 > 0.3
    assert out["abstained"] is True


def test_high_confidence_freeze_requires_approval() -> None:
    node = make_abstain_node(0.3)
    out = node({"determination": _determination("high", "freeze", 0.95)})
    assert out["abstained"] is False
    assert out["approval_required"] is True


def test_review_does_not_require_approval() -> None:
    node = make_abstain_node(0.3)
    out = node({"determination": _determination("medium", "review", 0.9)})
    assert out["approval_required"] is False
    assert out["abstained"] is False
