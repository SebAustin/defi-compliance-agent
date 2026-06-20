"""Close node: final-recommendation precedence + audit append."""

from __future__ import annotations

from pathlib import Path

from defi_agent.audit.log import AuditLog
from defi_agent.nodes.close import make_close_node
from defi_agent.state import FiredRule, HumanDecision, RiskDetermination, TraceResult


def _det(rec: str = "freeze", tier: str = "high", conf: float = 0.9) -> RiskDetermination:
    return RiskDetermination(
        risk_tier=tier,  # type: ignore[arg-type]
        recommendation=rec,  # type: ignore[arg-type]
        rationale="x",
        confidence=conf,
        citations=[FiredRule(rule_id="CHAIN-001", cited_text="c", start_char=0, end_char=1)],
    )


def _trace() -> TraceResult:
    return TraceResult(
        max_depth=3,
        sanctioned_exposure=True,
        sanctioned_hop=1,
        mixer_exposure=False,
        mixer_hop=None,
        exposure_path=["0xSYNTH_A", "0xSYNTH_S"],
        peel_chain_detected=False,
        rapid_passthrough_detected=False,
    )


def test_auto_close_records_audit(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    node = make_close_node(log, 3)
    out = node(
        {
            "case_id": "c1",
            "address": "0xA",
            "tx_context": "x",
            "determination": _det(),
            "trace": _trace(),
        }
    )
    assert out["final_recommendation"] == "freeze"
    assert log.verify() is True
    assert len(log.entries_for("c1")) == 1
    assert log.entries_for("c1")[0].rule_ids_cited == ["CHAIN-001"]


def test_override_is_honored(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    node = make_close_node(log, 3)
    state = {
        "case_id": "c1",
        "address": "0xA",
        "tx_context": "x",
        "determination": _det(),
        "approval_status": "overridden",
        "human_decision": HumanDecision(
            action="override", actor="officer", override_recommendation="clear"
        ),
    }
    assert node(state)["final_recommendation"] == "clear"


def test_pending_freeze_becomes_review(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    node = make_close_node(log, 3)
    state = {
        "case_id": "c1",
        "address": "0xA",
        "tx_context": "x",
        "determination": _det(),
        "approval_status": "pending",
    }
    assert node(state)["final_recommendation"] == "review"  # never auto-freeze


def test_abstained_becomes_review(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    node = make_close_node(log, 3)
    state = {
        "case_id": "c1",
        "address": "0xA",
        "tx_context": "x",
        "determination": _det(),
        "abstained": True,
    }
    assert node(state)["final_recommendation"] == "review"
