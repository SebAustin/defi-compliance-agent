"""End-to-end graph: clean clears; high-risk freeze gates; timeout never freezes."""

from __future__ import annotations

from typing import Any

import pytest

from defi_agent.graph import build_graph
from defi_agent.nodes.approval_gate import InProcessDecisionSource
from defi_agent.state import HumanDecision

FREEZE = (
    '```determination\n{"risk_tier": "high", "recommendation": "freeze", "confidence": 0.95}\n```'
)
SANCTION_CITE = [("CHAIN-001", "sanctioned address within 1 hop")]


def _case(cases: list[dict[str, Any]], typology: str) -> dict[str, Any]:
    return next(c for c in cases if c["typology"] == typology)


@pytest.mark.asyncio
async def test_clean_case_clears_without_model(
    tmp_path: Any, eval_cases: list[dict[str, Any]], fake_anthropic_factory: Any, build_deps: Any
) -> None:
    case = _case(eval_cases, "clean")
    client = fake_anthropic_factory("unused")
    deps = build_deps(client=client, audit_path=tmp_path / "audit.jsonl")
    state = await build_graph(deps).ainvoke(
        {"case_id": case["case_id"], "address": case["address"], "tx_context": case["tx_context"]}
    )
    assert state["final_recommendation"] == "clear"
    assert deps.audit.verify() is True
    assert not client.messages.calls  # clean short-circuits the model


@pytest.mark.asyncio
async def test_direct_sanctioned_freezes_after_approval(
    tmp_path: Any, eval_cases: list[dict[str, Any]], fake_anthropic_factory: Any, build_deps: Any
) -> None:
    case = _case(eval_cases, "direct_sanctioned")
    source = InProcessDecisionSource()
    source.resolve(case["case_id"], HumanDecision(action="approve", actor="officer"))
    client = fake_anthropic_factory(FREEZE, SANCTION_CITE)
    deps = build_deps(
        client=client, audit_path=tmp_path / "a.jsonl", decision_source=source, timeout=1.0
    )
    state = await build_graph(deps).ainvoke(
        {"case_id": case["case_id"], "address": case["address"], "tx_context": case["tx_context"]}
    )
    assert state["approval_status"] == "approved"
    assert state["final_recommendation"] == "freeze"
    assert deps.audit.entries_for(case["case_id"])[0].rule_ids_cited == ["CHAIN-001"]


@pytest.mark.asyncio
async def test_freeze_timeout_stays_review_never_auto_freezes(
    tmp_path: Any, eval_cases: list[dict[str, Any]], fake_anthropic_factory: Any, build_deps: Any
) -> None:
    case = _case(eval_cases, "direct_sanctioned")
    client = fake_anthropic_factory(FREEZE, SANCTION_CITE)
    deps = build_deps(client=client, audit_path=tmp_path / "a.jsonl", timeout=0.02)
    state = await build_graph(deps).ainvoke(
        {"case_id": case["case_id"], "address": case["address"], "tx_context": case["tx_context"]}
    )
    assert state["approval_status"] == "pending"
    assert state["final_recommendation"] == "review"
