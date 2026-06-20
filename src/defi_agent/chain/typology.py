"""Rulebook loading and the screen mapping: TraceResult -> fired rules.

Five heuristics map to the five core rulebook clauses. The mapping is the screen
node's whole logic and is kept here (pure, testable) rather than inline.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from defi_agent.state import FiredHeuristic, TraceResult

RULEBOOK_PATH = Path(__file__).resolve().parent / "rulebook.jsonl"

# Sanctioned hops that count as "indirect" exposure (CHAIN-002).
INDIRECT_SANCTIONED_HOPS = (2, 3)


class Rule(BaseModel):
    """A single rulebook clause."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str
    title: str
    category: str
    clause: str


@lru_cache(maxsize=1)
def load_rulebook(path: str | None = None) -> dict[str, Rule]:
    """Load the rulebook as ``{rule_id: Rule}``."""
    p = Path(path) if path else RULEBOOK_PATH
    rules: dict[str, Rule] = {}
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        rule = Rule.model_validate_json(line)
        rules[rule.rule_id] = rule
    return rules


def screen_trace(trace: TraceResult) -> list[FiredHeuristic]:
    """Map a completed trace to the list of rules that fired.

    Sanctioned exposure is exclusive by distance: hop 1 is direct (CHAIN-001),
    hops 2-3 are indirect (CHAIN-002). Mixer, peel-chain, and pass-through fire
    independently.
    """
    fired: list[FiredHeuristic] = []

    hop = trace.sanctioned_hop
    if hop == 1:
        fired.append(
            FiredHeuristic(
                rule_id="CHAIN-001",
                category="sanctions",
                detail="Direct sanctioned exposure (1 hop).",
                hop_distance=1,
            )
        )
    elif hop in INDIRECT_SANCTIONED_HOPS:
        fired.append(
            FiredHeuristic(
                rule_id="CHAIN-002",
                category="sanctions",
                detail=f"Indirect sanctioned exposure ({hop} hops).",
                hop_distance=hop,
            )
        )

    if trace.mixer_exposure:
        fired.append(
            FiredHeuristic(
                rule_id="CHAIN-003",
                category="obfuscation",
                detail=f"Mixer interaction (hop {trace.mixer_hop}).",
                hop_distance=trace.mixer_hop,
            )
        )

    if trace.peel_chain_detected:
        fired.append(
            FiredHeuristic(
                rule_id="CHAIN-004",
                category="structuring",
                detail="Peel-chain layering pattern across sequential hops.",
            )
        )

    if trace.rapid_passthrough_detected:
        fired.append(
            FiredHeuristic(
                rule_id="CHAIN-005",
                category="layering",
                detail="Rapid pass-through of substantially equal value.",
            )
        )

    return fired
