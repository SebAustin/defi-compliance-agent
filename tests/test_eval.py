"""The mocked eval (oracle) proves the full pipeline is consistent and the gate holds."""

from __future__ import annotations

import pytest
from evals.run_eval import build_eval_graph, evaluate, gate_ok, load_cases


@pytest.mark.asyncio
async def test_mock_eval_full_run_meets_gate() -> None:
    cases = load_cases(0)
    summary = await evaluate(build_eval_graph(live=False), cases)
    assert summary["n"] == 80
    assert summary["false_negative_rate"] == 0.0
    assert summary["citation_coverage"] == 1.0
    assert summary["sanctioned_exposure_recall"] == 1.0
    assert summary["risk_tier_accuracy"] == 1.0
    assert gate_ok(summary) is True


@pytest.mark.asyncio
async def test_every_typology_has_zero_misses() -> None:
    summary = await evaluate(build_eval_graph(live=False), load_cases(0))
    for typology, stats in summary["by_typology"].items():
        assert stats["misses"] == 0, f"{typology} had misses"
