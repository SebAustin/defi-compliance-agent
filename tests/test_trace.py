"""Trace tests: planted sanctioned/mixer paths are found at the correct depth."""

from __future__ import annotations

from tests.conftest import StoreFactory


def test_direct_sanctioned_found_at_hop_1(store_factory: StoreFactory) -> None:
    store = store_factory([("S", "A", 10.0)], {"S": "sanctioned", "A": "unknown"})
    scan = store.trace_exposure("A", 3)
    assert scan.sanctioned_hop == 1
    assert scan.exposure_path == ["A", "S"]


def test_sanctioned_found_at_depth_2_not_depth_1(store_factory: StoreFactory) -> None:
    # S -> P -> A : sanctioned source is two hops upstream of A.
    store = store_factory(
        [("S", "P", 10.0), ("P", "A", 9.0)],
        {"S": "sanctioned", "P": "unknown", "A": "unknown"},
    )
    assert store.trace_exposure("A", 1).sanctioned_hop is None
    scan2 = store.trace_exposure("A", 2)
    assert scan2.sanctioned_hop == 2
    assert scan2.exposure_path == ["A", "P", "S"]


def test_sanctioned_at_depth_3_boundary(store_factory: StoreFactory) -> None:
    store = store_factory(
        [("S", "H1", 8.0), ("H1", "H2", 7.0), ("H2", "A", 6.0)],
        {"S": "sanctioned", "H1": "unknown", "H2": "unknown", "A": "unknown"},
    )
    assert store.trace_exposure("A", 2).sanctioned_hop is None
    assert store.trace_exposure("A", 3).sanctioned_hop == 3


def test_mixer_hop_reported(store_factory: StoreFactory) -> None:
    store = store_factory([("M", "A", 5.0)], {"M": "mixer", "A": "unknown"})
    scan = store.trace_exposure("A", 3)
    assert scan.mixer_hop == 1
    assert scan.sanctioned_hop is None


def test_clean_address_has_no_exposure(store_factory: StoreFactory) -> None:
    store = store_factory([("B", "A", 5.0)], {"B": "unknown", "A": "unknown"})
    scan = store.trace_exposure("A", 3)
    assert scan.sanctioned_hop is None
    assert scan.mixer_hop is None
    assert scan.exposure_path == []


def test_unknown_address_is_safe(store_factory: StoreFactory) -> None:
    store = store_factory([], {})
    scan = store.trace_exposure("0xMISSING", 3)
    assert scan == scan.__class__(None, None, [])
