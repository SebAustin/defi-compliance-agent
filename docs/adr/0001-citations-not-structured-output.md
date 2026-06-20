# ADR 0001: Citations API and structured output are mutually exclusive

**Status:** Accepted

## Context

The build artifact specified that the determination node should use both the Anthropic
Citations API (to cite rule clause text) and structured/forced-tool output (to
return a typed `RiskDetermination` JSON object) in the same API call.

The Anthropic API returns **HTTP 400** when Citations and forced-tool / structured
JSON output are enabled together. The two features cannot be active in a single
`messages.create` call.

Additionally, the artifact pinned `anthropic==0.40.0`. The Citations API was not
available until a later release; it required upgrading to `anthropic==0.111.0`
(see [ASSUMPTIONS.md](../../ASSUMPTIONS.md) — the `langchain-anthropic` dependency
was also dropped because it required `anthropic>=0.41.0` and was unused anyway).

## Decision

Make a **single citations-enabled call** with no forced tool / structured output.

The determination model is instructed via the system prompt to end its response with
an exact fenced code block:

```
```determination
{"risk_tier": "...", "recommendation": "...", "confidence": 0.0}
```
```

The determination node (`nodes/determination.py`) parses this block with a regex
(`_FENCE_RE`) into a `RiskDetermination` pydantic model. Citations are extracted
from `CitationCharLocation` blocks in the response content, mapped back to rule IDs
via `document_title`, and stored as `FiredRule` objects in `determination.citations`.

A parse failure raises `DeterminationParseError` (never a silent `clear`). A
`review` or `freeze` result with zero citations raises `CitationContractError`.
Both errors are hard failures defined in `exceptions.py`.

Clean cases (no fired heuristics) short-circuit to a deterministic `_clean_determination()`
that cites CHAIN-029 (the baseline clean-provenance rule) with confidence 0.95 —
no API call is made.

## Consequences

- **Citation coverage is a hard invariant.** A passing eval run is 100% cited by
  construction (the CI gate checks `citation_coverage >= 0.99`).
- **Model output contract is fragile.** If Sonnet omits the `determination` fence,
  `DeterminationParseError` is raised. The fallback regex `_OBJECT_RE` attempts to
  recover the last JSON object in the response before raising.
- **`anthropic` must be >= the release that shipped Citations.** The project is now
  pinned to `anthropic==0.111.0` and `langchain-anthropic` is removed entirely.
- **No structured output guarantees from the API.** The confidence and tier values
  are model-produced and validated by pydantic on parse; invalid values raise
  `DeterminationParseError`.
