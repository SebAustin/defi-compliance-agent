"""Split-conformal abstention threshold.

Nonconformity score is ``1 - confidence``. The threshold tau is the finite-sample
conformal quantile of nonconformity over correctly-decided calibration cases:
the ``ceil((n+1)(1-alpha))``-th smallest score. An address whose nonconformity
exceeds tau (i.e. confidence below ``1 - tau``) is abstained to human review.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from defi_agent.logging import get_logger

log = get_logger(__name__)

DEFAULT_TAU = 0.5  # conservative: abstain whenever confidence < 0.5, until calibrated


def compute_tau(nonconformities: list[float], alpha: float) -> float:
    """Finite-sample-corrected conformal quantile at level ``1 - alpha``."""
    scores = sorted(nonconformities)
    n = len(scores)
    if n == 0:
        log.warning("calibration_empty_default_tau", default=DEFAULT_TAU)
        return DEFAULT_TAU
    rank = math.ceil((n + 1) * (1.0 - alpha))
    rank = max(1, min(rank, n))
    return float(scores[rank - 1])


def save_tau(path: str | Path, tau: float, alpha: float, n: int) -> None:
    """Persist the calibrated threshold to JSON."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"tau": tau, "alpha": alpha, "n_calibration": n}, indent=2) + "\n")
    log.info("calibration_saved", path=str(p), tau=tau, alpha=alpha, n_calibration=n)


def load_tau(path: str | Path, default: float = DEFAULT_TAU) -> float:
    """Load the calibrated threshold, or fall back to a conservative default."""
    p = Path(path)
    if not p.exists():
        log.warning("uncalibrated_default_tau", path=str(p), default=default)
        return default
    data = json.loads(p.read_text())
    return float(data["tau"])
