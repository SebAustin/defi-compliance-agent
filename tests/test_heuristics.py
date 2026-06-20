"""Heuristic tests: peel chain + pass-through fire on planted patterns, not noise."""

from __future__ import annotations

from defi_agent.chain.graph_store import ExposureScan
from defi_agent.chain.heuristics import (
    mixer_interaction,
    peel_chain,
    rapid_passthrough,
    sanctioned_proximity,
)
from tests.conftest import StoreFactory

_UNKNOWN5 = dict.fromkeys(["X0", "X1", "X2", "A"], "unknown")


def test_peel_chain_detects_planted_three_hop(store_factory: StoreFactory) -> None:
    # X0 -> X1 -> X2 -> A, each hop forwarding ~95% of value.
    store = store_factory([("X0", "X1", 100.0), ("X1", "X2", 95.0), ("X2", "A", 90.25)], _UNKNOWN5)
    assert peel_chain(store, "A") is True


def test_peel_chain_does_not_fire_on_single_hop(store_factory: StoreFactory) -> None:
    store = store_factory([("B", "A", 50.0)], {"B": "unknown", "A": "unknown"})
    assert peel_chain(store, "A") is False


def test_peel_chain_does_not_fire_on_irregular_values(store_factory: StoreFactory) -> None:
    # A big drop in the middle breaks the ~95%-forward run.
    store = store_factory([("X0", "X1", 100.0), ("X1", "X2", 10.0), ("X2", "A", 9.5)], _UNKNOWN5)
    assert peel_chain(store, "A") is False


def test_rapid_passthrough_detects_equal_value(store_factory: StoreFactory) -> None:
    store = store_factory(
        [("Y", "A", 30.0), ("A", "Z", 29.0)],
        {"Y": "unknown", "A": "unknown", "Z": "unknown"},
    )
    assert rapid_passthrough(store, "A") is True


def test_rapid_passthrough_requires_an_outflow(store_factory: StoreFactory) -> None:
    store = store_factory([("Y", "A", 30.0)], {"Y": "unknown", "A": "unknown"})
    assert rapid_passthrough(store, "A") is False


def test_rapid_passthrough_ignores_high_fan_out(store_factory: StoreFactory) -> None:
    edges = [("Y", "A", 30.0), *[("A", f"Z{i}", 9.0) for i in range(5)]]
    labels = {"Y": "unknown", "A": "unknown", **{f"Z{i}": "unknown" for i in range(5)}}
    store = store_factory(edges, labels)
    assert rapid_passthrough(store, "A") is False


def test_sanctioned_and_mixer_helpers() -> None:
    assert sanctioned_proximity(ExposureScan(2, None, [])) == 2
    assert sanctioned_proximity(ExposureScan(None, None, [])) is None
    assert mixer_interaction(ExposureScan(None, 1, [])) is True
    assert mixer_interaction(ExposureScan(None, None, [])) is False
