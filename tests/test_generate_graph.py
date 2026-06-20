"""The crux: the synthetic graph and the labeled cases are mutually consistent.

If these pass, the headline eval metrics are real — every planted case actually
screens to its expected rule, and every clean control fires nothing.
"""

from __future__ import annotations

import pytest

from defi_agent.chain.graph_store import TxGraphStore
from defi_agent.chain.typology import screen_trace
from defi_agent.data.generate_graph import GraphBuilder, generate, verify
from defi_agent.nodes.trace import make_trace_node

EXPECTED_EVAL = 80
EXPECTED_CALIBRATION = 40
EXPECTED_CLEAN = 20


@pytest.fixture(scope="module")
def built() -> GraphBuilder:
    return generate(42)


def test_generation_is_deterministic() -> None:
    assert generate(42).artifacts() == generate(42).artifacts()


def test_verify_passes_on_committed_data() -> None:
    assert verify(42) is True


def test_case_counts(built: GraphBuilder) -> None:
    assert len(built.eval_cases) == EXPECTED_EVAL
    assert len(built.calibration_cases) == EXPECTED_CALIBRATION
    assert sum(c.typology == "clean" for c in built.eval_cases) == EXPECTED_CLEAN


def test_every_case_screens_to_expected_rule(built: GraphBuilder) -> None:
    store = TxGraphStore(built.g)
    trace_node = make_trace_node(store, 3)
    failures: list[str] = []
    for case in [*built.eval_cases, *built.calibration_cases]:
        state = {"case_id": case.case_id, "address": case.address, "tx_context": case.tx_context}
        trace = trace_node(state)["trace"]
        fired = {f.rule_id for f in screen_trace(trace)}
        if case.expected_rule and case.expected_rule not in fired:
            failures.append(
                f"{case.case_id}/{case.typology}: want {case.expected_rule}, got {fired}"
            )
        if not case.expected_rule and fired:
            failures.append(f"{case.case_id}/clean fired {fired}")
    assert not failures, "\n".join(failures)


def test_clean_controls_fire_zero_rules(built: GraphBuilder) -> None:
    store = TxGraphStore(built.g)
    trace_node = make_trace_node(store, 3)
    cleans = [c for c in built.eval_cases if c.typology == "clean"]
    for case in cleans:
        state = {"case_id": case.case_id, "address": case.address, "tx_context": case.tx_context}
        trace = trace_node(state)["trace"]
        assert screen_trace(trace) == [], f"{case.case_id} should be clean"


def test_no_real_addresses_committed(built: GraphBuilder) -> None:
    # Every minted address is explicitly synthetic.
    assert all(n.startswith("0xSYNTH_") for n in built.g.nodes)


def test_sanctioned_recall_is_total_by_construction(built: GraphBuilder) -> None:
    store = TxGraphStore(built.g)
    trace_node = make_trace_node(store, 3)
    sanctioned_cases = [
        c for c in built.eval_cases if c.expected_rule in {"CHAIN-001", "CHAIN-002"}
    ]
    for case in sanctioned_cases:
        state = {"case_id": case.case_id, "address": case.address, "tx_context": case.tx_context}
        trace = trace_node(state)["trace"]
        assert trace.sanctioned_exposure is True
