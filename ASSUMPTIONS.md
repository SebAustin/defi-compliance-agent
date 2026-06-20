# Assumptions & Deviations

The build adopts the provided artifact as the source of truth. Where the artifact was
internally inconsistent, technically impossible, or under-specified, the following
decisions were made and logged here.

## Corrections to the artifact (genuine defects)

1. **Citations API ⊕ structured output are mutually exclusive.** The Anthropic API
   returns HTTP 400 if Citations and forced-tool / structured JSON are enabled in the
   same call. The determination node therefore makes **one citations-enabled call** and
   the verdict is emitted as a trailing fenced ` ```determination {json} ``` ` block,
   parsed into `RiskDetermination`. A parse failure raises `DeterminationParseError`
   (never a silent `clear`).

2. **Synthetic graph and eval cases are co-generated.** A purely random graph contains
   none of the structures the labeled cases assert. `data/generate_graph.py` plants
   deterministic labeled typology subgraphs and derives the 80 cases (+ a disjoint 40-case
   calibration split) from their anchors, with a quarantine radius keeping clean controls
   provably clean. This is what makes the headline metrics real.

3. **`_route` fix.** The sketch routed on `s.get("risk_tier_high")`, which no node sets.
   Routing now keys off `abstained` (→ human review) and `approval_required` (→ approval
   gate), both set by real nodes.

4. **`pyproject.toml` is valid TOML.** The artifact's `;`-separated snippet was pseudo-TOML.
   `ANN101`/`ANN102` were removed in ruff 0.8.0 and are NOT in the ignore list. mypy
   `ignore_missing_imports` is scoped to only the four stub-less libs (`networkx`,
   `qdrant_client`, `voyageai`, `slack_sdk`); scipy/numpy ship stubs and stay strict.

## Dependency / stack deviations

- **`langchain-anthropic` dropped.** `langchain-anthropic==0.3.4` requires
  `anthropic>=0.41.0`, which conflicts with the pinned `anthropic==0.40.0`. It is unused —
  determinations call the raw `anthropic` SDK to read Citations `char_location` blocks,
  which the langchain wrapper does not expose. Removing it keeps the `anthropic` pin and
  removes an unused dependency. LangGraph does not require it.

- **Model ids normalized to environment-canonical:** `claude-sonnet-4-6` (determinations),
  `claude-haiku-4-5-20251001` (ingest model field), `claude-opus-4-8` (eval judge). The
  artifact's `claude-haiku-4-5-20250929` and "Opus 4.7" were stale.

## Design decisions (under-specified by the artifact)

- **Ingest is deterministic, not an LLM call.** Parsing an address and attaching its
  on-graph label needs no model; keeping ingest deterministic is cheaper, faster, and fully
  testable. The `haiku_model` setting is retained for completeness.

- **Pydantic models are stored as objects in the LangGraph state** (not `.model_dump()`
  dicts). LangGraph's serializer handles pydantic models and the MVP uses no persistent
  checkpointer, so objects are ergonomic and safe and match the eval harness's attribute
  access (`determination.citations`).

- **Qdrant** runs in-memory (`location=":memory:"`) in tests and on-disk (`path=`) for the
  dev `make index` target — no mandatory Docker daemon for `pytest`.

- **Conformal calibration** uses split-conformal on a disjoint 40-case calibration split
  (not the 80 eval cases) to avoid leakage; τ is the finite-sample-corrected
  `ceil((n+1)(1-α))/n`-th smallest nonconformity score. Before calibration, a conservative
  default `τ = 0.5` is used with a WARNING.

- **Approval gate** resolves via an injected `DecisionSource`; the in-process production
  source is an `asyncio.Event` registry keyed by `approval_id`, resolved by a Slack callback
  or `POST /approvals/{id}`. Single-process only (MVP); multi-replica would need Redis.

## Guardrails honored

- All data synthetic; no real wallet addresses or sanctions list committed.
- No real secrets — `.env.example` placeholders only.
- Defensive screening only; the repo detects, it does not assist evasion.
- **Live eval prepared but not run** (user choice): build + tests fully mocked (zero spend).
- **Public GitHub repo creation + push authorized** by the user.
