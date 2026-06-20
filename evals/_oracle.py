"""Offline oracle for the mocked eval path (zero API spend).

``OracleAnthropic`` reads the fired-rule documents from the determination request
and returns the verdict those rules imply, with a citation back to the primary
rule. ``AutoApproveSource`` auto-completes the Slack approval gate so high-risk
freezes resolve in the eval (the artifact's "mock Slack to auto-complete").
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from anthropic.types import CitationCharLocation, TextBlock

from defi_agent.state import HumanDecision

# Fired rule -> (risk_tier, recommendation) the heuristics imply.
RULE_VERDICT: dict[str, tuple[str, str]] = {
    "CHAIN-001": ("high", "freeze"),
    "CHAIN-002": ("medium", "review"),
    "CHAIN-003": ("medium", "review"),
    "CHAIN-004": ("high", "freeze"),
    "CHAIN-005": ("medium", "review"),
}
ORACLE_CONFIDENCE = 0.95


class _OracleMessages:
    async def create(self, **kwargs: Any) -> Any:
        content = kwargs["messages"][0]["content"]
        docs = [b for b in content if isinstance(b, dict) and b.get("type") == "document"]
        primary_idx, primary = next(
            ((i, d) for i, d in enumerate(docs) if d.get("title") in RULE_VERDICT),
            (0, docs[0] if docs else None),
        )
        rule_id = str(primary["title"]) if primary else "CHAIN-029"
        tier, rec = RULE_VERDICT.get(rule_id, ("low", "clear"))
        clause = str(primary["source"]["data"]) if primary else ""
        cited = clause[:60]
        verdict = (
            f"Determination grounded in {rule_id}.\n"
            f'```determination\n{{"risk_tier": "{tier}", "recommendation": "{rec}", '
            f'"confidence": {ORACLE_CONFIDENCE}}}\n```'
        )
        citation = CitationCharLocation(
            type="char_location",
            cited_text=cited,
            document_index=primary_idx,
            document_title=rule_id,
            start_char_index=0,
            end_char_index=len(cited),
        )
        block = TextBlock(type="text", text=verdict, citations=[citation])
        return SimpleNamespace(content=[block])


class OracleAnthropic:
    """Duck-typed ``AsyncAnthropic`` that returns heuristic-consistent verdicts."""

    def __init__(self) -> None:
        self.messages = _OracleMessages()


class AutoApproveSource:
    """Decision source that approves every high-risk freeze immediately."""

    async def await_decision(self, approval_id: str, timeout_s: float) -> HumanDecision:  # noqa: ARG002
        return HumanDecision(action="approve", actor="eval-bot")

    def pending(self) -> list[str]:
        return []
