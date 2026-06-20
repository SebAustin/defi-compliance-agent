"""Rulebook index: deterministic embeddings, build + search, fired-rule union."""

from __future__ import annotations

from defi_agent.chain.indexer import FakeEmbedder, RulebookIndexer
from defi_agent.state import FiredHeuristic

RULEBOOK_SIZE = 30


def test_fake_embedder_is_deterministic_and_sized() -> None:
    embedder = FakeEmbedder(32)
    assert embedder.embed(["sanctioned"]) == embedder.embed(["sanctioned"])
    assert len(embedder.embed(["sanctioned"])[0]) == 32
    assert embedder.embed(["a"]) != embedder.embed(["b"])


def test_build_and_search() -> None:
    indexer = RulebookIndexer.in_memory(FakeEmbedder(64))
    assert indexer.build() == RULEBOOK_SIZE
    results = indexer.search("sanctioned exposure", top_k=5)
    assert len(results) == 5
    assert all(r.rule_id.startswith("CHAIN-") for r in results)


def test_relevant_rules_always_includes_fired(rulebook_indexer: RulebookIndexer) -> None:
    fired = [
        FiredHeuristic(rule_id="CHAIN-001", category="sanctions", detail="direct", hop_distance=1)
    ]
    rules = rulebook_indexer.relevant_rules(fired)
    assert any(r.rule_id == "CHAIN-001" for r in rules)
    # fired rule comes first so its clause is always among the cited documents.
    assert rules[0].rule_id == "CHAIN-001"


def test_relevant_rules_for_no_fired(rulebook_indexer: RulebookIndexer) -> None:
    rules = rulebook_indexer.relevant_rules([])
    assert len(rules) >= 1
