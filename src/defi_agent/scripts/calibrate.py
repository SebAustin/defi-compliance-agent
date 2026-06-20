"""Fit the conformal abstention threshold on the disjoint calibration split.

Runs the determination over the 40 calibration cases (LIVE — needs API keys),
keeps the correctly-decided ones, and fits tau as the finite-sample conformal
quantile of their nonconformity scores. The pure math is unit-tested; the live
runner is gated behind credentials.

Usage: ``uv run python -m defi_agent.scripts.calibrate``
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from defi_agent.conformal import compute_tau, save_tau
from defi_agent.logging import get_logger

if TYPE_CHECKING:
    from pathlib import Path

    from defi_agent.state import AddressCase

log = get_logger(__name__)


def nonconformities_from_results(results: list[tuple[bool, float]]) -> list[float]:
    """Nonconformity (1 - confidence) for the correctly-decided calibration cases."""
    return [1.0 - confidence for correct, confidence in results if correct]


def calibrate_from_results(
    results: list[tuple[bool, float]], alpha: float, path: str | Path
) -> float:
    """Compute and persist tau from (is_correct, confidence) pairs. Returns tau."""
    scores = nonconformities_from_results(results)
    tau = compute_tau(scores, alpha)
    save_tau(path, tau, alpha, len(scores))
    return tau


def run_calibration() -> float:  # pragma: no cover - live path, needs API keys
    """Run the determination over the calibration split and fit tau."""
    import asyncio
    import json

    from defi_agent.config import get_settings
    from defi_agent.data.generate_graph import CALIBRATION_JSONL
    from defi_agent.exceptions import ConfigError
    from defi_agent.graph import build_graph

    settings = get_settings()
    if not settings.anthropic_api_key:
        msg = "ANTHROPIC_API_KEY is required to run calibration"
        raise ConfigError(msg)

    graph = build_graph()
    rows = [json.loads(line) for line in CALIBRATION_JSONL.read_text().splitlines() if line.strip()]
    results: list[tuple[bool, float]] = []
    for row in rows:
        case_input: AddressCase = {
            "case_id": row["case_id"],
            "address": row["address"],
            "tx_context": row["tx_context"],
        }
        state = asyncio.run(graph.ainvoke(case_input))
        determination = state.get("determination")
        if determination is None:
            continue
        predicted = state.get("final_recommendation", determination.recommendation)
        correct = predicted == row["label"]
        results.append((correct, determination.confidence))

    tau = calibrate_from_results(results, settings.abstention_alpha, settings.conformal_path)
    log.info("calibration_complete", tau=tau, n=len(results))
    return tau


def main() -> None:  # pragma: no cover - live path
    run_calibration()


if __name__ == "__main__":  # pragma: no cover
    main()
