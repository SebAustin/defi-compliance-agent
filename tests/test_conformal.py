"""Conformal threshold: quantile math + persistence."""

from __future__ import annotations

from pathlib import Path

from defi_agent.conformal import DEFAULT_TAU, compute_tau, load_tau, save_tau


def test_compute_tau_empty_returns_default() -> None:
    assert compute_tau([], 0.05) == DEFAULT_TAU


def test_compute_tau_small_sample_clamps_to_max() -> None:
    # n=4, rank = ceil(5 * 0.95) = 5 -> clamped to 4 -> 4th smallest.
    assert compute_tau([0.4, 0.1, 0.3, 0.2], 0.05) == 0.4


def test_compute_tau_midrange_quantile() -> None:
    scores = [i / 100 for i in range(1, 101)]  # n=100
    # rank = ceil(101 * 0.95) = 96 -> 96th smallest = 0.96
    assert compute_tau(scores, 0.05) == 0.96


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "conformal.json"
    save_tau(path, 0.31, 0.05, 40)
    assert load_tau(path) == 0.31


def test_load_missing_returns_default(tmp_path: Path) -> None:
    assert load_tau(tmp_path / "absent.json", 0.55) == 0.55
