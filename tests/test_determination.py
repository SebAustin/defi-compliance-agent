"""Determination node: citation contract + sentinel-block parsing.

The hard contracts: a review/freeze with zero citations raises
``CitationContractError``; an unparseable verdict raises ``DeterminationParseError``
(never a silent clear); a clean case is cleared deterministically.
"""

from __future__ import annotations

import pytest

from defi_agent.config import SONNET_MODEL
from defi_agent.exceptions import CitationContractError, DeterminationParseError
from defi_agent.nodes.determination import make_determination_node
from defi_agent.state import FiredHeuristic

FREEZE_VERDICT = (
    '```determination\n{"risk_tier": "high", "recommendation": "freeze", "confidence": 0.9}\n```'
)

_FIRED = [
    FiredHeuristic(rule_id="CHAIN-001", category="sanctions", detail="direct", hop_distance=1)
]
_STATE = {"case_id": "t", "address": "0xSYNTH_A", "tx_context": "direct sanctioned"}


@pytest.mark.asyncio
async def test_valid_freeze_with_citation_parses(fake_anthropic_factory, rulebook_indexer) -> None:
    client = fake_anthropic_factory(
        f"Direct sanctioned exposure within one hop.\n{FREEZE_VERDICT}",
        [("CHAIN-001", "sanctioned address within 1 hop")],
    )
    node = make_determination_node(client, rulebook_indexer, SONNET_MODEL)
    out = await node({**_STATE, "fired_rules": _FIRED})
    det = out["determination"]
    assert det.recommendation == "freeze"
    assert det.risk_tier == "high"
    assert det.confidence == 0.9
    assert det.citations[0].rule_id == "CHAIN-001"
    assert client.messages.calls, "the model should have been called"


@pytest.mark.asyncio
async def test_freeze_without_citation_raises(fake_anthropic_factory, rulebook_indexer) -> None:
    client = fake_anthropic_factory(FREEZE_VERDICT, [])  # no citations attached
    node = make_determination_node(client, rulebook_indexer, SONNET_MODEL)
    with pytest.raises(CitationContractError):
        await node({**_STATE, "fired_rules": _FIRED})


@pytest.mark.asyncio
async def test_unparseable_output_raises(fake_anthropic_factory, rulebook_indexer) -> None:
    client = fake_anthropic_factory("No verdict block here at all.", [("CHAIN-001", "x")])
    node = make_determination_node(client, rulebook_indexer, SONNET_MODEL)
    with pytest.raises(DeterminationParseError):
        await node({**_STATE, "fired_rules": _FIRED})


@pytest.mark.asyncio
async def test_clean_case_is_cleared_without_model_call(
    fake_anthropic_factory, rulebook_indexer
) -> None:
    client = fake_anthropic_factory("unused")
    node = make_determination_node(client, rulebook_indexer, SONNET_MODEL)
    out = await node({**_STATE, "tx_context": "clean", "fired_rules": []})
    det = out["determination"]
    assert det.recommendation == "clear"
    assert det.risk_tier == "low"
    assert det.citations[0].rule_id == "CHAIN-029"
    assert not client.messages.calls, "clean cases must not call the model"
