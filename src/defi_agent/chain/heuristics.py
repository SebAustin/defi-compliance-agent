"""On-chain risk heuristics — pure functions over a trace / the graph store.

These mirror well-documented public typologies (sanctioned-address exposure,
mixer interaction, peel chains, rapid pass-through) and operate ONLY on the
synthetic graph. They detect; they never advise on evasion.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from defi_agent.chain.graph_store import ExposureScan, TxGraphStore

# -- peel-chain thresholds --------------------------------------------------
PEEL_MIN_LEN = 3  # CHAIN-004: "3 or more sequential hops"
PEEL_FORWARD_RATIO = 0.9  # each hop forwards >= 90% of the prior hop's value
PEEL_MAX_INCREASE = 1.05  # value must not grow materially toward the anchor
PEEL_MAX_HOPS = 6  # bound the upstream walk

# -- pass-through thresholds -------------------------------------------------
PASSTHROUGH_RATIO = 0.9  # forwarded value >= 90% of received value
PASSTHROUGH_MAX_DEGREE = 3  # "no other activity": low in/out degree


def sanctioned_proximity(scan: ExposureScan) -> int | None:
    """Return the hop distance to the nearest sanctioned entity, or ``None``."""
    return scan.sanctioned_hop


def mixer_interaction(scan: ExposureScan) -> bool:
    """Whether a mixer was reached within the trace depth."""
    return scan.mixer_hop is not None


def peel_chain(
    store: TxGraphStore,
    addr: str,
    *,
    min_len: int = PEEL_MIN_LEN,
    ratio: float = PEEL_FORWARD_RATIO,
) -> bool:
    """Detect a peel chain: a run of >= ``min_len`` sequential hops upstream that
    each forward ~most of the prior hop's value (a layering indicator).

    Walks the dominant inbound-value chain upstream from ``addr`` and looks for a
    run where each anchor-ward edge carries between ``ratio`` and
    ``PEEL_MAX_INCREASE`` of the next upstream edge's value.
    """
    chain_values: list[float] = []
    current = addr
    visited: set[str] = {addr}
    for _ in range(PEEL_MAX_HOPS):
        in_edges = store.in_edges_values(current)
        if not in_edges:
            break
        pred, value = max(in_edges, key=lambda e: e[1])
        if pred in visited:
            break
        chain_values.append(value)
        visited.add(pred)
        current = pred

    run = 1
    best = 1
    for i in range(1, len(chain_values)):
        downstream = chain_values[i - 1]  # closer to the anchor
        upstream = chain_values[i]  # further from the anchor
        if upstream > 0 and ratio * upstream <= downstream <= upstream * PEEL_MAX_INCREASE:
            run += 1
            best = max(best, run)
        else:
            run = 1
    return best >= min_len


def rapid_passthrough(
    store: TxGraphStore,
    addr: str,
    *,
    ratio: float = PASSTHROUGH_RATIO,
    max_degree: int = PASSTHROUGH_MAX_DEGREE,
) -> bool:
    """Detect rapid pass-through: receives and forwards ~the same value with no
    other activity (consistent with layering)."""
    ins = store.in_edges_values(addr)
    outs = store.out_edges_values(addr)
    if not ins or not outs:
        return False
    if len(ins) > max_degree or len(outs) > max_degree:
        return False
    v_in = max(v for _, v in ins)
    v_out = max(v for _, v in outs)
    lo, hi = sorted((v_in, v_out))
    return hi > 0 and lo >= ratio * hi
