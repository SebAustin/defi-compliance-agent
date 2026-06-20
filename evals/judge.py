"""LLM-as-judge for determination quality (Opus). Live only; not gated.

Scores how well the rationale matches the transaction context, 0.0-1.0. Used in
the ``--live`` eval to report a resolution-quality signal alongside the headline
metrics; never part of the CI gate.
"""

from __future__ import annotations

import re

from defi_agent.config import OPUS_JUDGE_MODEL

_SCORE_RE = re.compile(r"([01](?:\.\d+)?)")

JUDGE_SYSTEM = (
    "You are a senior compliance reviewer auditing an automated determination. "
    "Given the transaction context and the agent's rationale, rate how well the "
    "rationale is justified by the context on a scale from 0.0 to 1.0. Reply with "
    "only the number."
)


async def judge_determination(tx_context: str, rationale: str) -> float:  # pragma: no cover - live
    """Return a 0.0-1.0 quality score from Opus."""
    import os

    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    message = await client.messages.create(
        model=OPUS_JUDGE_MODEL,
        max_tokens=16,
        system=JUDGE_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": f"Context: {tx_context}\nRationale: {rationale}\nScore:",
            }
        ],
    )
    text = "".join(b.text for b in message.content if getattr(b, "type", None) == "text")
    match = _SCORE_RE.search(text)
    return float(match.group(1)) if match else 0.0
